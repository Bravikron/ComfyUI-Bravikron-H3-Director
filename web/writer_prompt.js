export const defaultModel = "qwen3vl_4b_fp8_scaled.safetensors";
const formatRules = "Stop when the last action of the idea is done. Add nothing after it. One paragraph, no headings, only the text. The idea can be in any language. Always write the text in English.";
export const instructions = `Turn the idea into a video description. The image is the first frame.

Step by step:
1. Split the idea into its actions, in the same order.
2. For each action write 1 or 2 sentences with the SAME person doing the SAME verb to the SAME person. Only add how: which hand, direction, speed. Every action in the idea must be in the text. Never skip one and never write the opposite.
3. If a person or object in the idea is not in the image, say where it comes from: a person enters the frame, an object is picked up from nearby by the one who uses it.
4. End with one sentence for the camera and one sentence with real sounds.

Use strong, specific verbs. Avoid "slowly", "gently" and similar words unless the user asks for slow movement. Use "real-time, natural speed" when it fits.

Example idea: a girl walks in, the boy stands up and hands the girl a book
Example text: A girl enters from the left and walks toward the boy. The boy pushes his chair back and stands up. He picks up a book from the table with his right hand. He holds the book out to the girl, and she takes it with both hands. The camera stays still. The sounds are footsteps and a chair scraping on the floor.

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
