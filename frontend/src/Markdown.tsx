import React from 'react';

function inline(value: string) {
  return value.split(/(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)/g).filter(Boolean).map((part, index) => {
    if (part.startsWith('**') && part.endsWith('**')) return <strong key={index}>{part.slice(2, -2)}</strong>;
    if (part.startsWith('*') && part.endsWith('*')) return <em key={index}>{part.slice(1, -1)}</em>;
    if (part.startsWith('`') && part.endsWith('`')) return <code key={index}>{part.slice(1, -1)}</code>;
    return part;
  });
}

export default function Markdown({ text }: { text: string }) {
  const lines = text.split('\n');
  const blocks: React.ReactNode[] = [];
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i].trim();
    if (line.startsWith('|') && line.endsWith('|')) {
      const rows: string[][] = [];
      while (i < lines.length && lines[i].trim().startsWith('|') && lines[i].trim().endsWith('|')) {
        rows.push(lines[i].trim().slice(1, -1).split('|').map(cell => cell.trim()));
        i++;
      }
      i--;
      if (rows.length >= 2 && rows[1].every(cell => /^:?-{3,}:?$/.test(cell))) {
        blocks.push(<div className="md-table-scroll" key={blocks.length}><table><thead><tr>{rows[0].map((cell, j) => <th key={j}>{inline(cell)}</th>)}</tr></thead><tbody>{rows.slice(2).map((row, j) => <tr key={j}>{row.map((cell, k) => <td key={k}>{inline(cell)}</td>)}</tr>)}</tbody></table></div>);
      } else rows.forEach(row => blocks.push(<div key={blocks.length}>{inline(row.join(' | '))}</div>));
    } else if (!line) {
      blocks.push(<div className="md-gap" key={blocks.length} />);
    } else if (/^[-*] /.test(line)) {
      blocks.push(<div className="md-list" key={blocks.length}>• {inline(line.slice(2))}</div>);
    } else if (/^\d+\. /.test(line)) {
      blocks.push(<div className="md-list" key={blocks.length}>{inline(line)}</div>);
    } else if (/^#{1,3} /.test(line)) {
      blocks.push(<strong className="md-heading" key={blocks.length}>{inline(line.replace(/^#{1,3} /, ''))}</strong>);
    } else {
      blocks.push(<div key={blocks.length}>{inline(line)}</div>);
    }
  }
  return <>{blocks}</>;
}
