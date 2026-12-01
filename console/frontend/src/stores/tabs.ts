import { defineStore } from 'pinia'
import { ref } from 'vue'

export interface TabItem {
  name: string
  title: string
  closable: boolean
  face?: 'console' | 'voice'
  navKey?: string
}

const OVERVIEW_NAME = 'overview'

export const useTabsStore = defineStore('tabs', () => {
  const tabs = ref<TabItem[]>([])
  const activeTab = ref<string>(OVERVIEW_NAME)

  function openTab(tab: Omit<TabItem, 'closable'> & { closable?: boolean }): void {
    const existing = tabs.value.find((t) => t.name === tab.name)
    if (!existing) {
      tabs.value.push({ closable: true, ...tab })
    } else {
      existing.title = tab.title
    }
    activeTab.value = tab.name
  }

  function closeTab(name: string): void {
    const tab = tabs.value.find((t) => t.name === name)
    if (!tab || !tab.closable) return

    const idx = tabs.value.indexOf(tab)
    tabs.value.splice(idx, 1)

    if (activeTab.value === name) {
      const fallback = tabs.value.find((t) => t.name === OVERVIEW_NAME) ?? tabs.value[Math.max(0, idx - 1)]
      activeTab.value = fallback?.name ?? OVERVIEW_NAME
    }
  }

  function closeOtherTabs(name: string): void {
    tabs.value = tabs.value.filter((t) => t.name === name || !t.closable)
    activeTab.value = name
  }

  function closeAllTabs(): void {
    tabs.value = tabs.value.filter((t) => !t.closable)
    activeTab.value = tabs.value[0]?.name ?? OVERVIEW_NAME
  }

  function setActive(name: string): void {
    if (tabs.value.some((t) => t.name === name)) {
      activeTab.value = name
    }
  }

  function hasTab(name: string): boolean {
    return tabs.value.some((t) => t.name === name)
  }

  function setTabTitle(name: string, title: string): void {
    const tab = tabs.value.find((t) => t.name === name)
    if (tab) tab.title = title
  }

  return { tabs, activeTab, openTab, closeTab, closeOtherTabs, closeAllTabs, setActive, hasTab, setTabTitle }
})