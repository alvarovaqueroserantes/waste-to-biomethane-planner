/**
 * Strips debug/internal content from raw LLM-generated investment memo markdown
 * before displaying to investors. Removes template placeholder errors, Windows
 * file paths, and internal-only sections (Scenario config, Artefacts, raw Audit).
 */

const HIDDEN_SECTION_HEADERS = [
  '## scenario',
  '## artefacts',
  '## artifacts',
  '## audit findings',
];

const SECTION_HEADER_RE = /^#{1,3}\s+/;

export function sanitizeMemo(raw: string): string {
  if (!raw) return '';

  const lines = raw.split('\n');
  const out: string[] = [];
  let skipSection = false;

  for (const line of lines) {
    const trimmed = line.trim();

    // Detect section headers and decide whether to hide the section
    if (SECTION_HEADER_RE.test(trimmed)) {
      const lower = trimmed.toLowerCase();
      skipSection = HIDDEN_SECTION_HEADERS.some((h) => lower.startsWith(h));
    }

    if (skipSection) continue;

    // Drop lines that are pure template placeholder artifacts
    if (/\{[a-z_]+\}/.test(trimmed) && trimmed.length < 80) continue;

    // Drop lines that are Windows absolute paths
    if (/^-?\s*[A-Z]:\\/.test(trimmed)) continue;
    if (/[A-Z]:\\Users\\/i.test(trimmed)) continue;

    // Drop lines complaining about unfilled template variables
    if (/template placeholder/i.test(trimmed)) continue;
    if (/variable substitution/i.test(trimmed)) continue;
    if (/wasn['']t filled in/i.test(trimmed)) continue;

    out.push(line);
  }

  // Collapse runs of 3+ blank lines to 2
  return out.join('\n').replace(/\n{3,}/g, '\n\n').trim();
}

/** Extract a named ## Section from a memo string. Returns null if not found. */
export function extractMemoSection(memo: string, heading: string): string | null {
  const headingLower = heading.toLowerCase();
  const lines = memo.split('\n');
  let capturing = false;
  const sectionLines: string[] = [];

  for (const line of lines) {
    const trimmed = line.trim();
    if (SECTION_HEADER_RE.test(trimmed)) {
      if (trimmed.toLowerCase().startsWith(`## ${headingLower}`)) {
        capturing = true;
        continue;
      } else if (capturing) {
        break; // hit next section
      }
    }
    if (capturing) sectionLines.push(line);
  }

  const result = sectionLines.join('\n').trim();
  return result || null;
}

/** Parse agent status blocks from memo markdown.
 *  Looks for patterns like "## Agent Name\n- Status: ok\n- Summary: ..."
 */
export interface AgentBlock {
  name: string;
  status: string;
  summary: string;
}

const AGENT_SECTION_NAMES: Record<string, string> = {
  'data completeness': 'Data & Regulatory',
  'logistics': 'Logistics & Topology',
  'chemical engineering': 'Chemical Engineering',
  'investment tribunal (cfo': 'Investment Tribunal',
};

export function parseAgentBlocks(memo: string): AgentBlock[] {
  const blocks: AgentBlock[] = [];
  if (!memo) return blocks;

  const lines = memo.split('\n');
  let current: AgentBlock | null = null;

  for (const line of lines) {
    const trimmed = line.trim();

    if (/^##\s+/.test(trimmed)) {
      if (current) blocks.push(current);
      current = null;
      const headLower = trimmed.replace(/^##\s+/, '').toLowerCase();
      for (const [key, label] of Object.entries(AGENT_SECTION_NAMES)) {
        if (headLower.startsWith(key)) {
          current = { name: label, status: 'ok', summary: '' };
          break;
        }
      }
      continue;
    }

    if (!current) continue;

    const statusMatch = trimmed.match(/^-\s*status:\s*(.+)$/i);
    if (statusMatch) { current.status = statusMatch[1].trim().toLowerCase(); continue; }

    const summaryMatch = trimmed.match(/^-\s*summary:\s*(.+)$/i);
    if (summaryMatch) { current.summary = summaryMatch[1].trim(); continue; }

    // Accumulate plain text into summary if short and no dash prefix
    if (!trimmed.startsWith('-') && !trimmed.startsWith('#') && trimmed.length > 0 && current.summary.length < 200) {
      current.summary = (current.summary ? current.summary + ' ' : '') + trimmed;
    }
  }

  if (current) blocks.push(current);
  return blocks;
}
