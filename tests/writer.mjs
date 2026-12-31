import {strict as assert} from "node:assert";
import {readFileSync} from "node:fs";
import {instructionText, instructions, writerGraph, defaultModel} from "../web/writer_prompt.js";
import {readyPrompt, missingTriggers, addTrigger, graph, settings} from "../web/profiles.js";

for (const [seconds,words] of [[5,70],[7,78],[10,90],[12,95],[14,100]]) {
  const idea = "Момичето подава книга на момчето.";
  const full = instructionText(instructions,idea,seconds,1);
  assert.equal(instructionText(instructions,idea,seconds,1," \n "),full);
  assert.equal(full,instructions.replace("{IDEA}",idea).replace("{SECONDS}",seconds).replace("{WORDS}",words));
  const two = instructionText(instructions,idea,seconds,2);
  assert.ok(two.includes("The second image is the last frame. The final action must end in that position."));
  const none = instructionText(instructions,idea,seconds,0);
  assert.ok(none.startsWith("Turn the idea into a video description. There is no image."));
  assert.ok(!none.includes("3. If a person") && none.includes("4. End"));
  const chain = writerGraph(defaultModel,two,78,["a.png","b.png"]);
  assert.deepEqual(chain.writer.inputs.last,["last",0]);
  assert.equal(chain.first.inputs.image,"a.png");
  assert.equal(chain.last.inputs.image,"b.png");
  assert.deepEqual(Object.keys(writerGraph(defaultModel,none,79,[])),["writer"]);
}
const own = "Use short sentences. Add headings. {IDEA}";
for (const template of [instructions,"Use a wide shot. {IDEA}"]) {
  const prompt = instructionText(template,"A robot pivots.",10,2,own);
  assert.ok(prompt.includes("The second image is the last frame."));
  assert.ok(prompt.includes("Extra instructions from the user:\n"+own));
  assert.ok(!prompt.includes("Your own instructions:"));
  assert.ok(prompt.indexOf("A robot pivots.") < prompt.indexOf(own));
  const rules = prompt.slice(prompt.indexOf(own)+own.length);
  assert.ok(rules.includes("take priority"));
  assert.ok(rules.includes("One paragraph, no headings, only the text."));
  assert.ok(rules.endsWith("Always write the text in English.\n\nText:"));
}
assert.ok(instructionText("Custom {IDEA}","{SECONDS} $&",5,0).endsWith("{SECONDS} $&"));
const raw = process.argv[2] ? readFileSync(process.argv[2],"utf8") :
  " integrated_multimodal_description: Waves\noverall_soundscape: Surf\nnon_diegetic_music: N/A\n";
assert.ok(readyPrompt(raw));
assert.equal(readyPrompt("overall_soundscape: leave this alone"),false);
const lora = {enabled:true,file:"style.safetensors",strength:1,trigger:"ivy"};
const rows = [lora,lora,{...lora,trigger:"a+b.$&"},{...lora,enabled:false,trigger:"off"},
  {...lora,strength:0,trigger:"zero"},{...lora,file:"",trigger:"none"},{...lora,trigger:" "}];
const shot = "integrated_multimodal_description: [Shot 1] ivyland. [Shot 2] Sky.\noverall_soundscape: Birds\nnon_diegetic_music: N/A";
assert.deepEqual(missingTriggers("Walk.",rows),[]);
assert.deepEqual(missingTriggers(shot,rows),["ivy","a+b.$&"]);
const inserted = addTrigger(shot,"a+b.$&");
const prefix = "Picture 1 (from [Shot 1]) is referenced.\n";
assert.equal(addTrigger(prefix+shot,"a+b.$&"),prefix+inserted);
assert.equal(inserted,shot.replace("[Shot 1]",()=>"[Shot 1] a+b.$&,"));
assert.deepEqual(missingTriggers(inserted,rows),["ivy"]);
assert.deepEqual(missingTriggers(addTrigger(inserted,"ivy"),rows),[]);
assert.equal(addTrigger(shot.replace("[Shot 1] ",""),"ivy"),shot.replace("[Shot 1]","[Shot 1] ivy,"));
for (const mode of ["fast","pika","quality"]) {
  const s = settings({action:raw,speech:"Do not add this",background:"Noise",photo:"a.png",lastPhoto:"b.png",
    seconds:5,expert:{},format:"9:16",size:"medium",gpu:16,mode,loras:[lora],timedPhotos:[]});
  assert.equal(graph(s,"Director")[10].inputs.prompt,raw);
  assert.ok(graph({...s,action:"Walk."},"Director")[10].inputs.prompt.includes("Do not add this"));
}
console.log("Writer instructions, images and complete H3 prompt passthrough OK");
