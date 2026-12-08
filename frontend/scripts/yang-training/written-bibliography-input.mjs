export function writtenBibliographyInput(suite,row){
  return `材料：${suite.source.title}\n`+
    suite.passages.filter(p=>p.id!=="H1" || row.includeHolding===true)
      .map(p=>`[${p.id}] ${p.text}`).join("\n")+
    `\n問題：${row.question}`;
}
