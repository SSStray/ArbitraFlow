import pytest

from app.config import Settings
from app.schemas.domain import FrozenDossierPayload
from app.workflows.service import DisputeOrchestrationService


@pytest.fixture
def settings(tmp_path):
    return Settings(
        data_dir=tmp_path,
        offline=True,
        store="local",
        admin_token=None,
        database_url=None,
        checkpoint_url=None,
        otlp_endpoint=None,
        langfuse_url=None,
    )


@pytest.fixture
def service(settings):
    svc = DisputeOrchestrationService(settings)
    yield svc
    svc.close()


@pytest.fixture
def cid(service):
    return service.seed_demo()["id"]


@pytest.fixture
def frozen(service, cid):
    return FrozenDossierPayload.model_validate(service.freeze(cid)["dossier"])


@pytest.fixture
def pending(service, cid, frozen):
    case = service.adjudicate(cid)
    return {
        "draft_hash": case["draft_hash"],
        "fencing_token": case["fencing_token"],
        "decision": "APPROVE",
    }


@pytest.fixture
def approved(service, cid, pending):
    row = service.review(cid, "approve", pending)
    return {k: row[k] for k in ("review_id", "draft_hash", "fencing_token")}
