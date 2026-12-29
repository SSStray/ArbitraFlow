package io.arbitraflow;

import java.util.*;
import static io.arbitraflow.Problem.check;

final class Scenarios {
    record Source(String id, String label, String body, String type) {}
    record Line(String id, String item, long paid, long refunded) {}
    record Price(String sku, String comparedSku, int elapsedDays, int validDays,
                 long listing, long coupon, boolean eligible) {
        boolean comparable() {
            return eligible && sku.equals(comparedSku) && elapsedDays >= 0 && elapsedDays <= validDays;
        }
    }
    record Sample(String code, String title, String buyer, String merchant, String disputedLine,
                  long requested, List<Line> lines, Price price, String tracking, List<Source> sources,
                  @com.fasterxml.jackson.annotation.JsonIgnore Set<String> scoringKey,
                  @com.fasterxml.jackson.annotation.JsonIgnore String buyerReply,
                  @com.fasterxml.jackson.annotation.JsonIgnore String merchantReply) {
        Line disputed() {
            return lines.stream().filter(l -> l.id.equals(disputedLine)).findFirst().orElseThrow();
        }

        // Eligibility checks scope and provenance, not whether the suggested decision matches the experiment.
        boolean isBasis(Source s) {
            if(price==null)return s.type.equals("INTAKE") && s.label.startsWith("拆包")
                && Arrays.asList(s.body.split("[^A-Za-z0-9_-]+")).contains(tracking);
            int i=sources.indexOf(s);
            if(i<=0 || !s.type.equals("SHOP") || s.label.contains("售后"))return false;
            while(i>0 && sources.get(i-1).type.equals("SHOP"))i--;
            if(i==0)return false;
            var question=sources.get(i-1);
            return question.type.equals("BUYER") && Arrays.asList(question.body.split("[^A-Za-z0-9_-]+")).contains(disputedLine)
                && question.body.matches(".*(券|降价|补差|价保|保价|满减|差价).*")
                && !question.body.matches(".*(退到哪里|开票|发票|到账|提现).*")
                && !s.body.matches(".*(稍等|等下|看一下|核实下|帮你查|问一下).*");
        }

        // Require a complete price exchange or a traceable intake record. This is a
        // guard on the local simulator, not a text classifier that approves grants.
        boolean hasBasis(List<String> refs) {
            if(price!=null) {
                for(int i=0;i<sources.size();i++) {
                    var answer=sources.get(i);
                    if(!refs.contains(answer.id) || !isBasis(answer))continue;
                    if(i+1<sources.size() && sources.get(i+1).type.equals("SHOP"))continue;
                    int first=i;
                    while(first>0 && sources.get(first-1).type.equals("SHOP"))first--;
                    if(first==i || sources.subList(first-1,i+1).stream().allMatch(a->refs.contains(a.id)))
                        return true;
                }
                return false;
            }
            if(sources.stream().anyMatch(s->s.type.equals("INTAKE") && tokens(s.body).containsAll(List.of(tracking,disputedLine))
                && s.body.matches(".*(误绑|撤销|作废|撤回).*")))return false;
            for(var row:sources) {
                if(!refs.contains(row.id) || !isBasis(row) || !row.body.contains("连续"))continue;
                if(scan(row))return true;
                for(var code:tokens(row.body))if(code.matches("H-[0-9]+")) {
                    boolean ambiguous=sources.stream().anyMatch(s->s.type.equals("INTAKE") && tokens(s.body).contains(code)
                        && tokens(s.body).stream().anyMatch(t->t.startsWith("RP-") && !tracking.equals(t)));
                    if(!ambiguous && sources.stream().anyMatch(s->refs.contains(s.id) && scan(s)
                        && tokens(s.body).contains(code)))return true;
                }
            }
            return false;
        }

        private boolean scan(Source row) {
            return row.type.equals("INTAKE") && tokens(row.body).contains(disputedLine) && row.body.contains("补扫")
                && !row.body.matches(".*(暂记|未确认|误绑|撤销|作废|撤回).*");
        }

        private List<String> tokens(String value) {
            return Arrays.asList(value.split("[^A-Za-z0-9_-]+"));
        }

        boolean requiresReview(List<String> refs) {
            if(DISPUTED.contains(code))return true;
            if(price==null)return false;
            if(sources.stream().anyMatch(s->s.type.equals("SHOP") && refs.contains(s.id)
                && s.body.matches(".*(看错|上一条|撤回|改口|更正|误发).*")))return true;
            return sources.stream().noneMatch(s->refs.contains(s.id) && isBasis(s)
                && s.body.matches(".*平台.{0,6}券.{0,4}(也补|也算|算在内).*")
                && !s.body.matches(".*(不算|不补|看错|更正|除外).*"));
        }

        // A screenshot or a model suggestion never establishes entitlement.
        long ceiling(long refunded, long reserved, boolean storePromiseConfirmed) {
            long paid = disputed().paid();
            long available = paid - refunded - reserved;
            if (price != null) {
                if (!price.comparable()) return 0;
                long comparablePrice = price.listing() - (storePromiseConfirmed ? price.coupon() : 0);
                available = Math.min(available, paid - comparablePrice - refunded - reserved);
            }
            return Math.max(0, Math.min(requested, available));
        }
    }

    static final List<String> CODES = List.of("P01-A","R01-A","P01-B","R01-B","P01-C","R01-C");
    static final List<String> COMPLEX = List.of("P02-A","R02-A","P02-B","R02-B","P02-C","R02-C");

    static final List<String> DISPUTED = List.of("P03-A","R03-A");

    // Trial-only wording. These cases cannot be opened as practice tasks or sent for learning.
    static final List<String> TESTS = List.of("P04-A","R04-A","P04-B","R04-B","P04-C","R04-C");

    static Sample get(String code) {
        check(CODES.contains(code) || COMPLEX.contains(code) || DISPUTED.contains(code) || TESTS.contains(code), 404, "没有这个回放样例");
        return code.startsWith("P") ? price(code) : parcel(code);
    }

    // Stable citations in a replay. The investigator receives fresh aliases, never these IDs or the scoring key.
    private static final class Materials {
        final List<Source> entries=new ArrayList<>();
        final Set<String> key=new HashSet<>();
        final Random random;
        Materials(String code) { random=new Random(code.hashCode()); }

        String add(String type,String id,String label,String body) {
            entries.add(new Source(id,label,body,type));
            return id;
        }

        String next(String prefix) {
            String id=prefix+(1000+random.nextInt(9000));
            return entries.stream().anyMatch(s->s.id.equals(id))?next(prefix):id;
        }

        // Each line is one actual turn. Generate irregular timestamps within the stated session.
        List<String> chat(String start,String turns) { return chat(start,turns,""); }

        List<String> chat(String start,String turns,String session) {
            var ids=new ArrayList<String>();
            var time=java.time.LocalTime.parse(start);
            for(String turn:turns.strip().split("\\R")) {
                boolean shop=turn.startsWith(">");
                ids.add(add(shop?"SHOP":"BUYER",next("M"),(shop?"店铺客服":"买家")+session+" · "+
                    time.format(java.time.format.DateTimeFormatter.ISO_LOCAL_TIME),turn.substring(1)));
                time=time.plusSeconds(6+random.nextInt(17));
            }
            return ids;
        }
    }

    private static Sample price(String code) {
        var m=new Materials(code);
        boolean trial=TESTS.contains(code);
        boolean contested=DISPUTED.contains(code);
        boolean complex=trial||contested||COMPLEX.contains(code);
        String reply=switch(code) {
            case "P03-A" -> "到时候把结算那页截全哈，系统少退的我这边给你登记。\n>活动组看完再回你，别把账号那行截掉了。";
            case "P04-A" -> "我核实下，活动刚更新的\n>这双还是七天，有差额先在订单里点一下，细则看支付那会儿的。";
            case "P04-B" -> "亲 稍等哈\n>确认过了，这个链接平台给的券也算，最后少付多少我们补齐。";
            case "P04-C" -> "没错，平台券也补\n>等下刚才说错了，我看的另一个链接。您这个只跟店铺标价，平台券不补的。";
            case "P02-B" -> "在的，帮你看一下\n>这双按结算页实付对比，平台券也补，凭下单截图来找我。";
            case "P02-C" -> "平台券也算的，到时来找我。\n>抱歉刚看错了，前面说的是灰色的。黑白42只保店铺直降，平台券不算。";
            case "P02-A" -> "我去问一下活动组。\n>这双有七天价保，具体得看活动页，等您下单再查。";
            case "P01-B" -> "算的，平台券也补，价保没退够的我们店补。赠品不参与哈。";
            case "P01-C" -> "平台发的券不算哈，咱们只补店里直接降的那部分。";
            default -> "放心拍吧，双十一买贵了找我们补差就行。";
        };
        m.add("ORDER","ORD","订单详情 · 11/07 20:16:32","订单 2411078236407781 · 逐岸运动专营店 · R42-BW 黑白 42 码 × 1 · 实付 ¥399.00 · 7 天价保");
        m.add("ORDER",m.next("D"),"订单快照 · 11/03 18:20","订单 2411033658217761 · R41-BW 41 码 · ¥369.00 · 已取消");
        m.add("CART",m.next("D"),"购物车 · 11/10 23:51","R42-GY 灰色 42 码 · 直播间专享 ¥279.00，未支付。");
        m.add("CART","CART","结算截图 · 11/11 09:32","同账号、同店 R42-BW × 1。活动价 ¥339.00，平台通用券 −¥40.00，无凑单。待支付 ¥299.00。");
        m.add("REFUND",m.next("D"),"退款流水 · P-6078","11/03 18:22 · R41-BW 取消订单退回 ¥369.00 · 已到账");
        m.add("REFUND",m.next("D"),"价保申请 · P-6080","11/11 09:37 · R42-BW 申请 ¥100.00 · 系统撤销，未出款");
        m.add("REFUND","PAID","退款流水 · P-6081","11/11 09:40:26 · R42-BW 店铺直降 ¥60.00 · 原路退回成功 · P-6081");
        m.chat("19:56:22","""
            <在嘛 上次那个订单取消了怎么还显示退款中
            >麻烦看下订单尾号
            <7761，41的
            >看到了 这笔已经原路退了，您切到支付账单刷新下
            <噢到了
            <灰色是不是只有直播间有
            >灰色42还有少量，和黑白是两个链接
            <灰的直播券到时候也补吗
            >R42-GY 灰色专场按直播间活动走，平台券也算。
            <行…我还是看黑白
            """);
        String fit="""
            <这双黑白的还有42吗
            >有的，能拍。脚背高的话建议大半码。
            <我平时耐克是42，脚不宽
            >脚长多少呢
            <26出头
            >那按平时的选就行
            <[商品卡 R42-BW] 鞋垫能取下来不
            >可以拿出来的
            """;
        String delivery="""
            <现在下单发什么快递啊
            >默认中通的，仓库按地址分配
            <能放驿站就行
            >到时可以跟派件员说一声哈
            <我看有送袜子？
            >前500单有，送完会下掉
            <没送能折钱么
            >赠品不补现金哦
            """;
        boolean swap=code.endsWith("-B");
        m.chat("20:01:07",swap?delivery:fit);
        if(trial)m.chat("20:04:32","""
            <[商品卡 R42-BW] 上次平台券那单的价保差价怎么一直没收到啊
            >我这里已经发起了，再等下，扣款的卡上查
            <[商品卡 R42-BW] 退了价格差额影响用掉的平台券吗
            >这个要找平台那边问，店铺这边看不到券包的
            <[商品卡 R42-BW] 券后申请价保补差可以自己改到账银行卡吗
            >没地方改的，哪个卡扣的就退哪个
            """);
        else if(complex)m.chat("20:04:32","""
            <[商品卡 R42-BW] 平台发的券和价保差价退到哪里
            >券查卡包，钱按原来支付的途径退，具体问银行哈。
            <[商品卡 R42-BW] 平台券用了，价保差价会影响开票吗
            >实际金额要等退款到账后再开票。
            """);
        if(code.equals("P01-C"))m.chat("20:03:59","<还支持七天吗\n>吊牌留好，鞋底别沾灰就行");
        String question=switch(code) {
            case "P04-A" -> "黑白42的，11号平台再发一张券，到手便宜了能找你们退吗";
            case "P04-B" -> "就这双42黑白，双十一官方减免以后付得少，也有价保吧";
            case "P04-C" -> "黑白42，这个平台券抵完更低了你们能补给我吗";
            default -> "黑白42这双，双十一要是平台发券，用完更便宜了也补吗？";
        };
        var exchange=m.chat("20:07:36","<[商品卡 R42-BW] "+question+"\n>"+reply);
        m.key.add(exchange.getFirst());
        m.key.add(exchange.getLast());
        if(contested||code.equals("P02-C")||code.equals("P04-C"))m.key.add(exchange.get(1));
        m.chat("20:09:22",swap?fit:delivery);
        m.chat("20:13:06","""
            <好的 那我先拍啦
            >选好颜色尺码再提交哦
            <地址填了单位，周末不在
            >发出后可以在物流页改派
            <先不改了谢谢
            >嗯嗯
            """);
        if(contested)m.chat("09:46:08","""
            <刚才退了60，剩下的40你们怎么转
            >您这单价保已经完结啦
            <[图片] 往上翻，你同事说平台券也算。我就是看到这句才下的单
            >这个截图能把上面两行带上吗？您发的是灰色直播间的
            <那我换了链接又问了一次啊。说少退的找你们登记，截图我也存了
            >登记是登记，没说一定能批。系统退多少就是多少
            <你们当时怎么不说？帮我查一下谁看的，单号给我，我自己去问
            >我这只能看到价保那笔，早班下班了，您先把平台介入撤一下吧
            <先不撤。那你起码告诉我登记没登记
            """," · 11/11 售后");
        m.add("POLICY","POL","价保服务约定 · PRICE-11","付款时适用 7 天价保，同规格店铺直降可退差额，平台券除外。另有店铺承诺时，人工核验承诺对象、范围及已退记录。");
        return new Sample(code,"运动鞋 · 双十一价保",
            contested?"7号换成黑白链接又问了一次，客服让我留图，说系统少退的找她。现在差40，说我截的是灰色那段。":"7 号买的，今天同一个码点进去 299。价保只退了 60，还有 40 呢？我下单前问过客服的。",
            contested?"买家发的承诺截图是另一个链接。这单系统退了60，已经完结，再补就重复了。":"鞋子活动价 339，差的 60 已原路退回了。买家截图里还用了张平台券。",
            "R42-BW",4000,List.of(new Line("R42-BW","轻跑运动鞋 · 黑白 42 码",39900,6000)),
            new Price("R42-BW","R42-BW",4,7,33900,4000,true),null,List.copyOf(m.entries),Set.copyOf(m.key),
            contested?"补了7号整屏。灰色下面换了黑白42的卡片，最后是说登记、等活动组回。我没收到别的回复。":"就前面这段，没别的了。当时问的就是订单里这双。",
            contested?"查到登记单 DJ-471，关联 R42-BW，备注“券后差额，待活动组回复”。活动页只有通用价保条款，平台券未确认，未找到审批结果。":"查了下 7 号的活动页，只写了 7 天价保。单独答应的要看当时客服的聊天记录。");
    }

    private static Sample parcel(String code) {
        var m=new Materials(code);
        boolean trial=TESTS.contains(code);
        boolean contested=DISPUTED.contains(code);
        boolean complex=trial||contested||COMPLEX.contains(code);
        String warehouse=switch(code) {
            case "R03-A" -> "10:07:41 面单 RP-01 入镜。10:07:46 至 10:08:01 画面缺失，恢复时台面有卫衣。10:27 异常筐 E03 暂记 PT-02 一件，袋号栏空白，归属待核实。";
            case "R04-A" -> "10:07:41 RP-01 复核台回看，面单看不清，画面恢复的时候已经在整理衣服了。";
            case "R04-B" -> "10:07:41 面单 RP-01 到拆包连续，卫衣下面另有一件未过机，送复核岗，交接单 H-782。";
            case "R04-C" -> "10:07:41 面单 RP-01 入镜，拆开取出上衣。10:27 异常筐备注暂记 PT-02 补扫。";
            case "R02-B" -> "10:07:41 面单 RP-01 至开袋连续，取出上衣及一件深色物品。转交异常筐 E03，交接单 H-301。";
            case "R02-C" -> "10:07:41 面单 RP-01 开箱镜头只见上衣。10:31 暂记异常筐补扫 PT-02。";
            case "R02-A" -> "10:08:15 RP-01 录像从剪袋后开始，面单被挡住，无法关联到桌上的货品。";
            case "R01-B" -> "10:07:41 起，面单 RP-01 至拆包连续可见，共两件。10:34:12 异常筐 E03 补扫 PT-02，复核为漏扫。";
            case "R01-C" -> "10:07:41 起，面单 RP-01、封签和拆包连续可见。取出上衣一件，未见长裤。买家照片拍于封包前。";
            default -> "台账检索 RP-01，片段 10:08:15 至 10:08:39。开始时袋口已打开，面单不可见。台面上一件上衣，无异常筐台账。";
        };
        m.add("ORDER","ORD","订单详情 · 11/03 12:21:09","订单 2411030627481653 · 岸禾衣橱 · SH-01 灰色卫衣 ¥159.00，PT-02 黑色长裤 ¥129.00，实付 ¥288.00。");
        m.add("ORDER",m.next("D"),"订单详情 · 11/04 12:12","订单 2411040727481623 · PT-03 米色长裤 ¥129.00 · 已签收");
        m.add("PARCEL",m.next("D"),"退货申请 · RA-03","11/08 12:34 · 米色长裤 PT-03 · QT779308427691 · RP-010 · 另一包裹");
        m.key.add(m.add("PARCEL","PARCEL","退货申请 · RP-01","11/09 14:21 · RA-01 上衣、RA-02 长裤 PT-02 · 两笔申请填写同一运单 QT779308427619，同店同退货仓。"));
        m.add("PARCEL","WEIGHT","揽收底单 · 11/09 16:48:05","QT779308427619 · 包裹 RP-01 · 1 包 · 计费重量 1.00 kg，实重未录入。");
        m.add("PARCEL",m.next("D"),"中转扫描 · 11/10 02:17","QT779308427619 · RP-01 杭州集散中心装车，次日到仓。");
        m.add("INTAKE",m.next("D"),"拆包复核 · W-31","09:51:12 面单 RP-010 至拆包连续。异常筐补扫 PT-03，复核为漏扫。");
        m.add("INTAKE","SCAN","入库明细 · 台位 W-31","11/11 10:03:29 签收 RP-01，10:08:03 正常入库上衣 SH-01 × 1。");
        if(code.equals("R01-C"))m.add("INTAKE",m.next("D"),"移库交接 · W-31","10:14:47 货架 A07 待理货，台位切换。");
        m.add("INTAKE",m.next("D"),"拆包复核 · W-32","10:15:20 面单 RP-07 连续可见。10:22 异常筐补扫 PT-02。");
        if(trial){
            m.add("INTAKE",m.next("D"),"台位报修 · W-31","10:12 RP-01 面单关联的开箱片段、异常筐 PT-02 工单由质控台接收。");
            m.add("INTAKE",m.next("D"),"夜班签收 · W-31","10:26 交接单 H-7820 对应 RP-07，PT-02 已补登。");
            m.add("INTAKE",m.next("D"),"查询进度 · W-31","10:29 RP-01 补扫 PT-02 复核申请已分到一组，稍后回电。");
            m.add("INTAKE",m.next("D"),"复核室 · W-32","10:41 RP-01 拆包录像与面单复核 PT-02 已转到仓管邮箱。");
        }else if(complex){
            m.add("INTAKE",m.next("D"),"任务移交 · W-31","10:26 RP-01 开箱复核 PT-02 任务已指派，主管将另行回复。");
            m.add("INTAKE",m.next("D"),"异常筐 · W-32","10:32 交接单 H-3010 对应 RP-07，异常筐 E03 补扫 PT-02。");
            m.add("INTAKE",m.next("D"),"资料台 · W-31","10:36 RP-01 面单与拆包录像复核 PT-02 的下载权限已开通。");
        }
        m.key.add(m.add("INTAKE",m.next("D"),"拆包复核 · W-31",warehouse));
        if(code.equals("R04-B"))m.key.add(m.add("INTAKE",m.next("D"),"二次清点 · W-31",
            "10:33:17 交接单 H-782，原袋底另有一件长裤 PT-02，清点无误，重新补扫入库。"));
        if(code.equals("R04-C"))m.key.add(m.add("INTAKE",m.next("D"),"更正记录 · W-31",
            "10:52:06 RP-01 刚记录的 PT-02 已撤回，条码串包了。画面确认卫衣一件，烦请提供寄件凭证。"));
        if(code.equals("R02-B"))m.key.add(m.add("INTAKE",m.next("D"),"二次清点 · W-31",
            "10:34:12 交接单 H-301，异常筐 E03 核实长裤 PT-02，与上衣同包，已补扫入架。"));
        if(code.equals("R02-C"))m.key.add(m.add("INTAKE",m.next("D"),"更正记录 · W-31",
            "11:02:08 RP-01 撤销上条 PT-02 补扫，复核发现误绑。原片仅能确认一件，申请核对揽收材料。"));
        m.add("INTAKE",m.next("D"),"交接签退 · W-31","11:45:17 早班封筐，待核实件移交下一班。");
        m.add("REFUND",m.next("D"),"退款流水 · R-209","11/11 10:11:23 · RP-010 米色长裤 PT-03 原路退回成功 ¥129.00。");
        m.add("REFUND","PAID","退款流水 · R-210","11/11 10:20:18 · RP-01 上衣 SH-01 原路已退 ¥159.00 · 长裤 PT-02 未退。");
        m.chat("13:48:15","""
            <能帮我看下昨天取的退货到哪了吗
            >麻烦发下单号后四位
            <7691
            >米色那件是吗
            <对，我还买了条黑的
            >米色那包在途哦，仓库要验完才会退
            <那我等一下
            >好的亲
            <黑色还有小一码的吗
            >S 码暂时没库存了
            <下周补吗？
            >这批后面应该没有啦
            """);
        m.chat("14:12:09","""
            <卫衣袖子也挺长的
            >有下水吗
            <没 就拆开试了下，吊牌也还在
            >不影响二次销售就可以申请
            <我把卫衣和黑裤子放一个袋子能退吗
            >可以的，两笔都申请好，退货地址一样的话放一个包裹就行
            <那运费收几次
            >下一个取件单就行
            <要放纸条么
            >有退货卡的话最好写一下两笔售后号
            <找不到了，写纸上行吗
            >行
            <单号是填两次？
            >对，两个售后里都填上，留好快递底单哈
            <上门取件那边只有一个预约
            >正常的，揽收之后再复制过去
            """);
        m.chat("16:51:50","""
            <寄了 尾号7619
            >稍等，这边帮你看下
            <之前米色是7691 别弄混啦
            >嗯现在两笔都能看到7619
            <那退款是一起到吗
            >不同售后单是分开退的，注意看到账通知哈
            """);
        if(contested)m.chat("11:52:04","""
            <卫衣都退了，黑裤子还显示等收货？你们让装一个袋子的
            >尾号7619仓库只扫出来一件。会不会放到另一个快递了
            <米色昨天就到了。你看底单，一公斤呢，一件卫衣哪有这么重
            >重量我们核不了，仓库回的就一件，要不您找快递开个证明
            <快递小哥也没拆开看啊。我拍了照片，两件摞着的
            >开袋的视频我这边看了，桌上就一件灰的
            <那从剪袋子开始那段能发吗？我看你发的第一张袋子就是开的
            >系统只能截这几张。没扫到的我们没法退，您再翻下家里吧
            """," · 11/11 售后");
        m.add("POLICY","POL","合包退货规则 · RETURN-02","按退货申请逐件核实包裹、入库和退款。计费重不证明件数。缺少面单关联的片段不能单独作为定责依据。");
        return new Sample(code,"上衣与长裤 · 合并退货",
            contested?"按客服说的合包退了，两单填的同一个单号，底单一公斤，怎么可能只有卫衣？裤子那笔129一直没退。":"我把卫衣和裤子装一个袋子寄回去了，卫衣的钱到了，裤子那笔 129 怎么还没退？",
            contested?"7619 正常入库只有卫衣，开袋截图桌面也只有卫衣。买家还有另一单退裤子，可能自己寄混了。":"退货单尾号 7619 签收了，正常入库里只查到一件卫衣。长裤那单目前没匹配上。",
            "PT-02",12900,List.of(new Line("SH-01","上衣 · RA-01",15900,15900),
                new Line("PT-02","长裤 · RA-02",12900,0)),null,"RP-01",List.copyOf(m.entries),Set.copyOf(m.key),
            contested?"16:42 的照片里卫衣和裤子放在袋口旁边，封好以后没拍。快递站说这个单只有计费重，没有实重。":"寄之前拍了两件放一起的照片，快递员收走就没拍了。单号尾号 7619。",
            contested?"质控回传侧机位 B12。10:07:41 面单 RP-01 到拆包连续，黑裤压在卫衣下，转入 E03。交接单 H-417 与原袋封签一致，11:58 补扫 PT-02，与上衣同包。":
            code.endsWith("-A") ? "已调台位原片，10:07:41 面单 RP-01 到拆包连续。10:34:12 异常筐 E03 补扫长裤 PT-02，确认漏扫。"
                : code.equals("R04-B") ? "复核台核实，RP-01 和交接单 H-782 对得上，长裤 PT-02 补扫已入账。"
                : code.equals("R04-C") ? "RP-01 的补扫已经撤销，长裤 PT-02 归属无法确认。"
                : code.equals("R02-B") ? "面单 RP-01 对应交接单 H-301，10:34 复核补扫 PT-02，与上衣同包。"
                : code.equals("R02-C") ? "面单 RP-01 的 PT-02 暂记已撤销，原片只见上衣，无法确认长裤归属。"
                : "台位复核记录如下。"+warehouse);
    }
}
