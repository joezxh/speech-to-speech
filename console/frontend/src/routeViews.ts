import type { Component } from 'vue'

const modules = import.meta.glob<Component>('./views/*.vue', { eager: true })

const viewMap: Record<string, () => Promise<Component>> = {}

for (const [path, mod] of Object.entries(modules)) {
  const match = path.match(/\.\/views\/(\w+)View\.vue$/)
  if (match) {
    const name = match[1].toLowerCase()
    viewMap[name] = () => Promise.resolve(mod.default ?? (mod as unknown as Component))
  }
}

export function resolveView(name: string): (() => Promise<Component>) | undefined {
  return viewMap[name]
}

export function hasView(name: string): boolean {
  return name in viewMap
}

export const KNOWN_ROUTE_NAMES = Object.keys(viewMap)