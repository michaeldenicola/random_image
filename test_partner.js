// Run with: node test_partner.js
const assert=require("assert"),fs=require("fs"),path=require("path");
const {readPrompt,writePrompt}=new Function(fs.readFileSync(path.join(__dirname,"partner.js"),"utf8")+";return {readPrompt,writePrompt}")();
const rules=JSON.parse(fs.readFileSync(path.join(__dirname,"prompt_rules.json"),"utf8"));
const model=id=>rules.models.find(m=>m.id===id);
const update=(text,id)=>{const r=readPrompt(text);return writePrompt(r.text,r.flags,model(id),rules)};

let r=update("/imagine prompt: a knight, rain --niji 6 --profile xp1wzqg --sref 3334207109 --sw 30 --stylize 100 --cref https://x.test/a.png --cw 20 --ar 2:3","Niji 8");
assert.equal(r.prompt,"a knight, rain --niji 8 --ar 2:3 --stylize 100 --sref 3334207109 --sw 30 --profile xp1wzqg");
assert.equal(r.notes.length,1);assert.match(r.notes[0],/Edit/);
r=update("a cat\n--ar 2:3\n ar 2:3\n--style raw\n style raw\n--s 5000 --iw 3","Niji 8");
assert.equal(r.prompt,"a cat --niji 8 --ar 2:3 --stylize 1000 --raw --iw 2");assert.equal(r.notes.length,2);
assert.equal(update("a cat --raw","Niji 6").prompt,"a cat --niji 6 --style raw");
assert.equal(update("a cat \u2014ar 3:2 \u2014p","v9").prompt,"a cat --v 9 --ar 3:2 --profile");
r=update("cat::2 dog::1 --style expressive --q 2 --sw 50","v9");
assert.equal(r.prompt,"cat, dog --v 9");assert.equal(r.notes.length,3);
assert.equal(update("cat::2 dog::1","Niji 6").prompt,"cat::2 dog::1 --niji 6");
assert.equal(update("x --sref 11::2 22 --sref 11::2 --ar 5","v9").prompt,"x --v 9 --sref 11::2 22");
assert.match(update("x --ar 6:1 --hd","v9").notes[0],/4:1/);
assert.match(update("x --p m7123 --sref 11 --sw 20","v9").notes[0],/Moodboards/);
assert.equal(update("x --tile","Niji 8").prompt,"x --niji 8 --tile");
assert.match(update("x --draft","Niji 8").notes[0],/Draft/);
console.log("prompt writer ok");
