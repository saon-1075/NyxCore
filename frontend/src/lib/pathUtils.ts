export function basename(p: string): string {
  return p.replace(/\\/g, '/').split('/').pop() ?? p
}

export function dirname(p: string): string {
  const parts = p.replace(/\\/g, '/').split('/')
  parts.pop()
  return parts.join('/') || '/'
}
