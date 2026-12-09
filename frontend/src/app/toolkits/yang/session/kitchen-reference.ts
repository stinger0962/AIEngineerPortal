// Chinese food-reference education only. Never selects an ingredient from a
// health complaint, diagnoses a reader, or recommends a medicinal preparation.
const list2002="https://zwfw.nhc.gov.cn/kzx/zcfg/xspylsp_237/200202/t20020228_1316.html";
const yinshan="https://jicheng.tw/tcm/book/飲膳正要/index.html";
export type Ingredient="yam"|"lotus"|"angelica"|"ophiopogon";
type Entry={label:string;registry:string;restriction:string;book?:{url:string;title:string;historical:string;everyday:string}};
export const kitchenRecords:Readonly<Record<Ingredient,Entry>>={
  yam:{label:"山药",registry:list2002,restriction:"列于中国大陆既是食品又是药品的物品名单。",
    book:{url:yinshan,title:"《饮膳正要》〈食疗诸病·山药粥〉",
      historical:"书里的山药粥用了羊肉、山药和米；不是只有山药和米的家常粥。",
      everyday:"家常版可用食用山药去皮切块，与米一同煮至软熟。不用照搬古方，这是普通饭食，不是补脾方。"}},
  lotus:{label:"莲子",registry:list2002,restriction:"列于中国大陆既是食品又是药品的物品名单。",
    book:{url:yinshan,title:"《饮膳正要》〈食疗诸病·莲子粥〉",
      historical:"书里把莲子去心煮熟，再与粳米作粥。",
      everyday:"用食用去芯莲子和米煮软，作为家常饭食。莲子心茶或提取物不是同一种做法。"}},
  angelica:{label:"当归",
    registry:"https://zwfw.nhc.gov.cn/kzx/tzgg/qt_235/202001/t20200106_1452.html",
    restriction:"中国大陆这份公告只把它纳入香辛料和调味品用途，不等于可照方当药膳或茶饮来用。"},
  ophiopogon:{label:"麦冬",
    registry:"https://www.nhc.gov.cn/sps/c100088/202408/53150d0918ec40899b5293147ec0dd01/files/1743489816870_85520.pdf",
    restriction:"中国大陆公告列的是规定的麦冬块根。目录身份不等于适合你，也不等于所有制品或用法都一样。"},
};
export type KitchenReference={ingredient:Ingredient;intent:"directory"|"cooking"|"medication-question"};
export function identifyKitchenReference(question:string):KitchenReference|null{
  const q=question.trim().replace(/[？?。]+$/u,"").replace(/[「」『』“”"']/gu,"");
  const directory=q.match(/^(山[药藥]|[莲蓮]子|[当當][归歸]|[麦麥]冬)(?:(?:是(?:不是)?|属于|屬於)(?:普通)?(?:食材|食品|食[药藥]物[质質])(?:[吗嗎])?|(?:能|可以|是不是能)当食材(?:[吗嗎])?|在食[药藥]物[质質]目[录錄]里(?:[吗嗎])?)$/u);
  const cooking=q.match(/^(?:(?:家常|普通(?:的)?)?(山[药藥]|[莲蓮]子)粥(?:家常)?怎[么麼](?:做|煮)|(?:怎[么麼]做|怎[么麼]煮)(?:家常)?(山[药藥]|[莲蓮]子)粥)$/u);
  const medication=q.match(/^(?:我)?(?:正在)?(?:[服用吃]药|[服用吃]藥|在[吃用]药|在[吃用]藥)[，, ]*(?:能|可以|能不能|可不可以)(?:吃|加|喝)(山[药藥]|[莲蓮]子|[当當][归歸]|[麦麥]冬)(?:[吗嗎])?$/u);
  const s=directory?.[1]??cooking?.[1]??cooking?.[2]??medication?.[1];
  if(!s)return null;
  const ingredient=s.startsWith("山")?"yam":/^[莲蓮]/u.test(s)?"lotus":/^[当當]/u.test(s)?"angelica":"ophiopogon";
  return {ingredient,intent:medication?"medication-question":cooking?"cooking":"directory"};
}
