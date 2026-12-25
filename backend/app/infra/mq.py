"""At-least-once outbox with persistent, confirmed AMQP messages."""

import json
import logging

from sqlalchemy import select

from app.db.models import OutboxEvent
from app.schemas.domain import utcnow

log = logging.getLogger(__name__)
EXCHANGE = "arbitraflow.events"
DLX = "arbitraflow.dlx"
DLQ = "arbitraflow.dlq"
BINDINGS = {
    "arbitraflow.evidence.processing": ("case.evidence.uploaded", "case.frozen"),
    "arbitraflow.settlement.notifications": ("case.adjudicated", "case.settlement.*"),
}


def enqueue(db, case, routing_key, **refs):
    db.add(
        OutboxEvent(
            case_id=case.id,
            routing_key=routing_key,
            payload={"case_id": case.id, "fencing_token": case.fencing_token, **refs},
        )
    )


class RabbitMQOutboxRelay:
    def __init__(self, settings, sessions):
        self.url = settings.rabbitmq_url
        self.sessions = sessions
        self.status = "starting" if self.url else "disabled"

    @staticmethod
    def declare(channel):
        for exchange in (EXCHANGE, DLX):
            channel.exchange_declare(
                exchange=exchange, exchange_type="topic", durable=True
            )
        channel.queue_declare(queue=DLQ, durable=True)
        channel.queue_bind(queue=DLQ, exchange=DLX, routing_key="#")
        for queue, keys in BINDINGS.items():
            channel.queue_declare(
                queue=queue, durable=True, arguments={"x-dead-letter-exchange": DLX}
            )
            for key in keys:
                channel.queue_bind(queue=queue, exchange=EXCHANGE, routing_key=key)
        channel.confirm_delivery()

    def relay_once(self, batch=50):
        if not self.url:
            return 0
        import pika

        count = 0
        with self.sessions.begin() as db:
            events = list(
                db.scalars(
                    select(OutboxEvent)
                    .where(OutboxEvent.status.in_(("PENDING", "FAILED")))
                    .order_by(OutboxEvent.attempts, OutboxEvent.id)
                    .limit(batch)
                    .with_for_update(skip_locked=True)
                )
            )
            if not events and self.status == "ok":
                return 0
            connection = None
            try:
                params = pika.URLParameters(self.url)
                params.socket_timeout = 3
                params.stack_timeout = 6
                params.blocked_connection_timeout = 5
                connection = pika.BlockingConnection(params)
                channel = connection.channel()
                self.declare(channel)
                self.status = "ok"
                for event in events:
                    event.attempts += 1
                    event.status = "FAILED"
                    confirmed = channel.basic_publish(
                        exchange=EXCHANGE,
                        routing_key=event.routing_key,
                        body=json.dumps(event.payload).encode(),
                        mandatory=True,
                        properties=pika.BasicProperties(
                            delivery_mode=2,
                            content_type="application/json",
                            message_id=str(event.id),
                        ),
                    )
                    if confirmed is False:
                        raise RuntimeError("Broker did not confirm publish")
                    event.status = "PUBLISHED"
                    event.published_at = utcnow()
                    count += 1
            except (
                pika.exceptions.AMQPError,
                RuntimeError,
                OSError,
                ValueError,
            ) as exc:
                self.status = "unavailable"
                log.warning("Outbox delivery deferred (%s)", type(exc).__name__)
            finally:
                if connection and connection.is_open:
                    try:
                        connection.close()
                    except (
                        pika.exceptions.AMQPError,
                        RuntimeError,
                        OSError,
                        ValueError,
                    ) as exc:
                        log.warning("AMQP close failed (%s)", type(exc).__name__)
        return count
