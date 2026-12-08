// Editorial prototype only. These low-risk examples do not classify a user's symptoms.
export const wellnessTopics = {
  "after-meal": {
    title: "饭后容易犯困",
    heading: "先试着调整一顿饭，不用戒主食",
    steps: [
      "可以先把午餐份量稍微减小。保留主食，同时搭配自己平时吃得惯的蛋白质和富含纤维的食物。",
      "每次先改一件事，观察饭后困倦什么时候开始、持续多久，和吃得很饱或前一晚睡眠不足有没有关系。",
    ],
    boundary: "这里说的是想睡，不是天旋地转或快晕倒。如果经常明显犯困、影响开车或工作，或餐后反复头晕，别只靠调整饮食，联系医生评估。困倦时不要开车。",
    source: {title: "克利夫兰诊所：饭后困倦", href: "https://my.clevelandclinic.org/health/articles/food-coma"},
  },
  "dry-mouth": {
    title: "口干舌燥",
    heading: "从喝水和口腔舒适度入手",
    steps: [
      "吃饭时可以小口喝水，食物太干就换成平时吃得惯、带水分的做法。",
      "如果能安全咀嚼，可以试无糖口香糖。不必为了缓解口干，特意吃某一种水果或买补品。",
    ],
    boundary: "口干不等于上火或阴虚。持续口干、或说话和吞咽受到影响，可以请牙医或医生帮你查原因。不要自行停用怀疑会导致口干的药。",
    source: {title: "美国国立牙科与颅面研究所：口干", href: "https://www.nidcr.nih.gov/health-info/dry-mouth"},
  },
} as const;
