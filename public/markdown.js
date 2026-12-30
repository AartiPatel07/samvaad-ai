// A small, safe renderer for the Markdown that models usually write:
// paragraphs, headings, lists, code, bold and citation numbers.
// It builds DOM nodes and never parses the text as HTML.

import { element } from "./ui.js";

const INLINE = /(\*\*[^*]+\*\*|`[^`]+`|\[\d+(?:\s*,\s*\d+)*\])/g;
const BULLET = /^\s*[-*]\s+(.*)$/;
const NUMBERED = /^\s*(\d+)[.)]\s+(.*)$/;
const HEADING = /^(#{1,6})\s+(.*)$/;
const FENCE = /^\s*```/;

// Add text with bold, code and citations to a node.
// `cite` turns a source number into a button, or returns null to keep the text.
function addInline(node, text, cite) {
  text.split(INLINE).forEach((part, index) => {
    if (index % 2 === 0) {
      node.append(part);
    } else if (part.startsWith("**")) {
      const strong = element("strong");
      addInline(strong, part.slice(2, -2), cite);
      node.append(strong);
    } else if (part.startsWith("`")) {
      node.append(element("code", part.slice(1, -1)));
    } else {
      const buttons = part.slice(1, -1).split(",").map((n) => cite(Number(n)));
      if (buttons.every(Boolean)) node.append(...buttons);
      else node.append(part);
    }
  });
}

export function renderMarkdown(container, text, cite = () => null) {
  const blocks = [];
  const lines = text.split("\n");
  let list = null;
  let paragraph = null;

  for (let index = 0; index < lines.length; index += 1) {
    const line = lines[index];
    const bullet = line.match(BULLET);
    const numbered = line.match(NUMBERED);
    const heading = line.match(HEADING);

    if (FENCE.test(line)) {
      const code = [];
      while (++index < lines.length && !FENCE.test(lines[index])) code.push(lines[index]);
      const pre = element("pre");
      pre.append(element("code", code.join("\n")));
      blocks.push(pre);
      list = paragraph = null;
    } else if (bullet || numbered) {
      const tag = bullet ? "UL" : "OL";
      if (!list || list.tagName !== tag) {
        list = element(tag);
        if (numbered) list.start = Number(numbered[1]);
        blocks.push(list);
      }
      const item = element("li");
      addInline(item, bullet ? bullet[1] : numbered[2], cite);
      list.append(item);
      paragraph = null;
    } else if (heading) {
      const node = element(heading[1].length < 3 ? "h3" : "h4");
      addInline(node, heading[2], cite);
      blocks.push(node);
      list = paragraph = null;
    } else if (!line.trim()) {
      list = paragraph = null;
    } else {
      if (paragraph) {
        paragraph.append(" ");
      } else {
        paragraph = element("p");
        blocks.push(paragraph);
        list = null;
      }
      addInline(paragraph, line.trim(), cite);
    }
  }
  container.replaceChildren(...blocks);
}
