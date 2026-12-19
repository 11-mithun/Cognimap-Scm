#!/bin/bash
# cheap registry re-check of the recorded blockers and of the 14-day rule (no web_search tokens)
j(){ node -e "let s='';process.stdin.on('data',d=>s+=d).on('end',()=>{try{const o=JSON.parse(s);console.log($1)}catch(e){console.log('ERR',s.slice(0,100))}})"; }
echo "today: $(date -u +%F)"
for p in @react-three/fiber @react-three/drei; do echo "$p dist-tags: $(npm view $p dist-tags --json 2>/dev/null | j 'JSON.stringify(o)')"; done
echo "three latest: $(npm view three dist-tags.latest 2>/dev/null)  typescript latest: $(npm view typescript dist-tags.latest 2>/dev/null)  eslint latest: $(npm view eslint dist-tags.latest 2>/dev/null)"
echo "typescript-eslint: $(npm view typescript-eslint@latest version 2>/dev/null) peers: $(npm view typescript-eslint@latest peerDependencies --json 2>/dev/null | j 'JSON.stringify(o)')"
echo "eslint-plugin-react: $(npm view eslint-plugin-react@latest version 2>/dev/null) peers: $(npm view eslint-plugin-react@latest peerDependencies --json 2>/dev/null | j 'JSON.stringify(o)')"
echo "eslint-config-next latest: $(npm view eslint-config-next@latest version 2>/dev/null) next latest: $(npm view next dist-tags.latest 2>/dev/null)"
for p in @geoman-io/leaflet-geoman-free @tanstack/react-query lucide-react; do echo "$p: $(npm view $p time --json 2>/dev/null | j 'Object.entries(o).filter(([k])=>/^\d+\.\d+\.\d+$/.test(k)).slice(-5).map(([k,v])=>k+"@"+v.slice(0,10)).join(", ")')"; done
