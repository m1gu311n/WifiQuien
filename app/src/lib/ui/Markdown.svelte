<script lang="ts">
  // Markdown básico sin HTML: el texto viene de fuera y nunca se inserta como código.
  let { text }: { text: string } = $props()

  interface Block { kind: 'h' | 'p' | 'ul' | 'ol' | 'pre'; lines: string[] }

  const blocks = $derived.by(() => {
    const out: Block[] = []
    let open = false
    let code = false
    for (const raw of text.split('\n')) {
      if (raw.trim().startsWith('```')) {
        code = !code
        if (code) out.push({ kind: 'pre', lines: [] })
        open = false
        continue
      }
      if (code) {
        out.at(-1)!.lines.push(raw)
        continue
      }
      const line = raw.trim()
      if (!line) {
        open = false
        continue
      }
      const h = line.match(/^#{1,6}\s+(.*)/)
      const ul = line.match(/^[-*•]\s+(.*)/)
      const ol = line.match(/^\d+[.)]\s+(.*)/)
      const kind = h ? 'h' : ul ? 'ul' : ol ? 'ol' : 'p'
      const body = (h ?? ul ?? ol)?.[1] ?? line
      const last = out.at(-1)
      if (kind === 'h' || !last || last.kind !== kind || (kind === 'p' && !open)) out.push({ kind, lines: [body] })
      else if (kind === 'p') last.lines[0] += ' ' + body
      else last.lines.push(body)
      open = kind === 'p'
    }
    return out
  })

  const parts = (s: string) => s.split(/(\*\*[^*]+\*\*|`[^`]+`)/).filter(Boolean)
</script>

{#snippet inline(s: string)}
  {#each parts(s) as p, i (i)}{#if p.startsWith('**') && p.length > 4}<b>{p.slice(2, -2)}</b>{:else if p.startsWith('`') && p.length > 2}<code>{p.slice(1, -1)}</code>{:else}{p}{/if}{/each}
{/snippet}

<div class="lesson">
  {#each blocks as b, i (i)}
    {#if b.kind === 'h'}<h2>{@render inline(b.lines[0])}</h2>
    {:else if b.kind === 'pre'}<pre>{b.lines.join('\n')}</pre>
    {:else if b.kind === 'ul'}<ul>{#each b.lines as l, j (j)}<li>{@render inline(l)}</li>{/each}</ul>
    {:else if b.kind === 'ol'}<ol>{#each b.lines as l, j (j)}<li>{@render inline(l)}</li>{/each}</ol>
    {:else}<p>{@render inline(b.lines[0])}</p>{/if}
  {/each}
</div>
