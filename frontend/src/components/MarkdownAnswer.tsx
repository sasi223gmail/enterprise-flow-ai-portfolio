import { Fragment, type ReactNode } from 'react'

type ListItem = {
  indent: number
  ordered: boolean
  text: string
  children: ListItem[]
}

type TableAlignment = 'left' | 'center' | 'right'

function renderInline(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|\*[^*]+\*)/g).filter(Boolean).map((part, index) => {
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={index}>{part.slice(2, -2)}</strong>
    }
    if (part.startsWith('*') && part.endsWith('*')) {
      return <em key={index}>{part.slice(1, -1)}</em>
    }
    return <Fragment key={index}>{part}</Fragment>
  })
}

function parseTableRow(line: string): string[] {
  const trimmed = line.trim().replace(/^\|/, '').replace(/\|$/, '')
  return trimmed.split(/(?<!\\)\|/).map(cell => cell.trim().replace(/\\\|/g, '|'))
}

function isTableSeparator(line: string): boolean {
  const cells = parseTableRow(line)
  return cells.length > 0 && cells.every(cell => /^:?-{3,}:?$/.test(cell))
}

function parseTable(lines: string[], start: number): { rows: string[][]; alignments: TableAlignment[]; next: number } {
  const header = parseTableRow(lines[start])
  const separator = parseTableRow(lines[start + 1])
  const alignments = separator.map(cell => {
    if (cell.startsWith(':') && cell.endsWith(':')) return 'center'
    if (cell.endsWith(':')) return 'right'
    return 'left'
  }) as TableAlignment[]
  const rows = [header]
  let index = start + 2

  while (index < lines.length && lines[index].trim().startsWith('|')) {
    rows.push(parseTableRow(lines[index]))
    index += 1
  }

  return { rows, alignments, next: index }
}

function renderTable(rows: string[][], alignments: TableAlignment[], key: number): ReactNode {
  const [header, ...body] = rows
  return (
    <div className="assistant-answer-table-wrap" key={key} style={{ maxWidth: '100%', overflowX: 'auto' }}>
      <table className="assistant-answer-table" style={{ borderCollapse: 'collapse', width: '100%', tableLayout: 'auto' }}>
        <thead>
          <tr>
            {header.map((cell, index) => (
              <th
                key={index}
                scope="col"
                style={{ textAlign: alignments[index] ?? 'left', padding: '0.65rem 0.8rem', whiteSpace: 'normal', borderBottom: '2px solid currentColor' }}
              >
                {renderInline(cell)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {body.map((row, rowIndex) => (
            <tr key={rowIndex}>
              {header.map((_, cellIndex) => (
                <td
                  key={cellIndex}
                  style={{ textAlign: alignments[cellIndex] ?? 'left', padding: '0.6rem 0.8rem', verticalAlign: 'top', borderBottom: '1px solid #d8dee8' }}
                >
                  {renderInline(row[cellIndex] ?? '')}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function parseList(lines: string[], start: number): { items: ListItem[]; next: number } {
  const roots: ListItem[] = []
  const stack: ListItem[] = []
  let index = start

  while (index < lines.length) {
    const match = /^(\s*)([-*+]|\d+\.)\s+(.*)$/.exec(lines[index])
    if (!match) break

    const item: ListItem = {
      indent: match[1].length,
      ordered: /^\d/.test(match[2]),
      text: match[3],
      children: [],
    }

    while (stack.length && stack[stack.length - 1].indent >= item.indent) stack.pop()
    const parent = stack[stack.length - 1]
    if (parent) parent.children.push(item)
    else roots.push(item)
    stack.push(item)
    index += 1
  }

  return { items: roots, next: index }
}

function renderList(items: ListItem[], ordered: boolean, keyPrefix: string): ReactNode {
  const Tag = ordered ? 'ol' : 'ul'
  return (
    <Tag>
      {items.map((item, index) => (
        <li key={`${keyPrefix}-${index}`}>
          {renderInline(item.text)}
          {item.children.length > 0 && renderList(item.children, item.children[0].ordered, `${keyPrefix}-${index}`)}
        </li>
      ))}
    </Tag>
  )
}

/**
 * Renders the safe Markdown subset used in Quality Team Agent responses.
 * Text is always rendered as React text; raw HTML from the model is never injected.
 */
export function MarkdownAnswer({ content }: { content: string }) {
  const lines = content.replace(/\r\n?/g, '\n').split('\n')
  const blocks: ReactNode[] = []
  let index = 0

  while (index < lines.length) {
    const line = lines[index].trim()
    if (!line) {
      index += 1
      continue
    }

    const heading = /^(#{1,3})\s+(.+)$/.exec(line)
    if (heading) {
      const level = heading[1].length
      const Heading = `h${level + 2}` as 'h3' | 'h4' | 'h5'
      blocks.push(<Heading key={index}>{renderInline(heading[2])}</Heading>)
      index += 1
      continue
    }

    if (
      index + 1 < lines.length &&
      line.startsWith('|') &&
      lines[index + 1].trim().startsWith('|') &&
      isTableSeparator(lines[index + 1])
    ) {
      const table = parseTable(lines, index)
      blocks.push(renderTable(table.rows, table.alignments, index))
      index = table.next
      continue
    }

    if (/^\s*([-*+]|\d+\.)\s+/.test(lines[index])) {
      const parsed = parseList(lines, index)
      blocks.push(<Fragment key={index}>{renderList(parsed.items, parsed.items[0]?.ordered ?? false, `list-${index}`)}</Fragment>)
      index = parsed.next
      continue
    }

    const paragraph: string[] = []
    while (
      index < lines.length &&
      lines[index].trim() &&
      !/^\s*([-*+]|\d+\.)\s+/.test(lines[index]) &&
      !/^#{1,3}\s+/.test(lines[index].trim()) &&
      !(index + 1 < lines.length && lines[index].trim().startsWith('|') && isTableSeparator(lines[index + 1]))
    ) {
      paragraph.push(lines[index].trim())
      index += 1
    }
    blocks.push(<p key={index}>{paragraph.map((part, partIndex) => <Fragment key={partIndex}>{partIndex > 0 && ' '}{renderInline(part)}</Fragment>)}</p>)
  }

  return <div className="assistant-answer-markdown">{blocks}</div>
}
