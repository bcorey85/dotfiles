// pi-permission-system always asks on nohup but decides `setsid <cmd>` as `<cmd>`.

import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

const SEPARATORS = new Set([";", "&", "|", "(", "\n"]);

export function nohupToSetsid(command: string): string {
	let out = "";
	let quote: string | null = null;
	let atCommandStart = true;
	for (let i = 0; i < command.length; i++) {
		const ch = command[i];
		if (quote) {
			if (ch === "\\" && quote === '"') {
				out += ch + (command[i + 1] ?? "");
				i++;
				continue;
			}
			if (ch === quote) quote = null;
			out += ch;
			continue;
		}
		if (ch === "'" || ch === '"') {
			quote = ch;
			atCommandStart = false;
			out += ch;
			continue;
		}
		const isNohupWord = atCommandStart && /^nohup\s/.test(command.slice(i, i + 6));
		if (isNohupWord) {
			out += "setsid";
			i += 4;
			continue;
		}
		if (SEPARATORS.has(ch)) atCommandStart = true;
		else if (!/\s/.test(ch)) atCommandStart = false;
		out += ch;
	}
	return out;
}

export default function (pi: ExtensionAPI) {
	pi.on("tool_call", async (event) => {
		if (event.toolName !== "bash") return undefined;
		const command = event.input.command;
		if (typeof command !== "string" || !command.includes("nohup")) return undefined;
		event.input.command = nohupToSetsid(command);
		return undefined;
	});
}
