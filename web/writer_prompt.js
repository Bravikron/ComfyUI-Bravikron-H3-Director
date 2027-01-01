export const defaultModel = "qwen3vl_4b_fp8_scaled.safetensors";
const formatRules = "End the scene with the last action in the idea. One paragraph, no headings, only the text. The idea can be in any language. Always write the text in English.";
export const instructions = `Turn the idea into a video description. The image is the first frame.

Step by step:
1. Keep to the action in the idea. Do not add new actions that the idea does not mention. Other people or animals in the shot may only react briefly.
2. Describe every action in the original order in 1 or 2 sentences per action. Keep the same subject, verb and target. Only add details of how it happens, such as which hand, direction or speed. In clips of 5 seconds or less, show the main action fully in frame.
3. If the main character is not visible in the start photo, say exactly which edge of the frame it enters from, already in motion, at a speed that fits the idea: fast for a jump, run or attack, calm for a quiet scene. If the idea uses an object that is not in the photo, say briefly where it comes from, for example already in the hand or picked up from nearby. Do not add other people, animals or objects.
4. End with one sentence for the camera and one sentence with real sounds from the action.

Use strong, specific verbs. Avoid "slowly", "gently" and similar words unless the user asks for slow movement. Use "real-time, natural speed" when it fits.

Example idea: a girl walks in, the boy stands up and hands the girl a book
Example text: A girl enters through the left edge of the frame, already walking briskly toward the boy. The boy stands up, picks up a book from beside him and hands it to her with his right hand. A steady wide shot keeps both of them fully in frame. Footsteps and the rustle of pages are audible.

${formatRules}

Idea: {IDEA}
Length: {SECONDS} seconds, about {WORDS} words
Text:`;

export function instructionText(template,idea,seconds,count,extra="") {
  const words = Math.round(seconds <= 10 ? 70 + (seconds-5)*4 : Math.min(100,90+(seconds-10)*2.5));
  const first = instructions.split("\n")[0];
  const last = "The second image is the last frame. The final action must end in that position.";
  if (!count) template = template.replace(first,"Turn the idea into a video description. There is no image.")
    .replace(instructions.split("\n").find(line=>line.startsWith("3. "))+"\n","");
  if (count === 2) template = template.startsWith(first) ? template.replace(first,first+" "+last) : last+"\n"+template;
  if (!template.includes("{IDEA}")) template += "\n\n"+instructions.slice(instructions.indexOf("Idea: {IDEA}"));
  const values = {IDEA:idea,SECONDS:seconds,WORDS:words};
  const own = extra.trim();
  if (own) template = template.replace(formatRules+"\n\n","").replace(/\nText:$/,"");
  const prompt = template.replace(/\{(IDEA|SECONDS|WORDS)\}/g,(_,name)=>values[name]);
  if (!own) return prompt;
  return prompt+"\n\nExtra instructions from the user:\n"+own+
    "\n\nThese output rules take priority over all other instructions:\n"+formatRules+"\n\nText:";
}

export function writerGraph(model,prompt,seed,images) {
  const inputs = {model,prompt,seed};
  const graph = {writer:{class_type:"BravikronH3Writer",inputs}};
  images.forEach((image,i) => {
    const key = i ? "last" : "first";
    graph[key] = {class_type:"LoadImage",inputs:{image}};
    inputs[key] = [key,0];
  });
  return graph;
}
