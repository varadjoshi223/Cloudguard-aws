// Node smoke test using a minimal DOM for the dashboard's render functions.
const fs=require('node:fs'), vm=require('node:vm'), assert=require('node:assert/strict')
const file=process.argv[2]||'dashboard/index.html'
const html=fs.readFileSync(file,'utf8')
const demo=JSON.parse(fs.readFileSync('dashboard/demo.json'))
const node=()=>({value:'',children:[],append(child){this.children.push(child)},replaceChildren(){this.children=[]}})
const ids=Object.fromEntries([...html.matchAll(/id="([^"]+)"/g)].map(m=>[m[1],node()]))
const document={getElementById:id=>ids[id],createElement:node}
vm.runInNewContext(html.split('<script>')[1].split('</script>')[0],{
 document,innerWidth:1200,fetch:async()=>({ok:true,json:async()=>demo})
})
setImmediate(()=>{
 assert.equal(ids.list.children.length,7)
 assert.equal(ids.mode.textContent,'Demo data')
 ids.details.children.find(n=>n.className==='related').children.at(-1).onclick()
 assert.equal(ids.details.children.find(n=>n.className==='DL'||n.children.length===14).children[7].textContent,'sg-demo')
 ids.search.value='notfound123'
 ids.search.oninput()
 assert.equal(ids.list.children.length,0)
 ids.search.value=''
 ids.severity.value='CRITICAL'
 ids.severity.onchange()
 assert.equal(ids.list.children.length,1)
 console.log('Viewer passed',file)
})
