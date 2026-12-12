import { Fragment, type ReactNode } from 'react'

type ListItem = {
  indent: number
  ordered: boolean
  text: string
  children: ListItem[]
}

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

    if (/^\s*([-*+]|\d+\.)\s+/.test(lines[index])) {
      const parsed = parseList(lines, index)
      blocks.push(<Fragment key={index}>{renderList(parsed.items, parsed.items[0]?.ordered ?? false, `list-${index}`)}</Fragment>)
      index = parsed.next
      continue
    }

    const paragraph: string[] = []
    while (index < lines.length && lines[index].trim() && !/^\s*([-*+]|\d+\.)\s+/.test(lines[index]) && !/^#{1,3}\s+/.test(lines[index].trim())) {
      paragraph.push(lines[index].trim())
      index += 1
    }
    blocks.push(<p key={index}>{paragraph.map((part, partIndex) => <Fragment key={partIndex}>{partIndex > 0 && ' '}{renderInline(part)}</Fragment>)}</p>)
  }

  return <div className="assistant-answer-markdown">{blocks}</div>
}
