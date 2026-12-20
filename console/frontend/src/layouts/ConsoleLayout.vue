<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'

import { buildNavGroups, type NavGroup, type NavMeta, type NavRow } from '@/router/nav'
import { useAuthStore } from '@/stores/auth'
import { useClusterStore } from '@/stores/cluster'
import { useConsoleStore } from '@/stores/console'
import { useLocaleStore } from '@/stores/locale'
import { DRAWER_BREAKPOINT, useShellStore } from '@/stores/shell'
import { useTabsStore, type TabItem } from '@/stores/tabs'
import { useVoiceStore } from '@/stores/voice'
import { contextMenuPosition, nextRovingIndex, shellContentClass } from './consoleLayout.viewmodel'
import { resolveView } from '@/routeViews'
import AccountWidget from '@/features/voice/components/AccountWidget.vue'
import PToast from '@/components/proto/PToast.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const consoleStore = useConsoleStore()
const clusterStore = useClusterStore()
const shell = useShellStore()
const tabs = useTabsStore()
const voice = useVoiceStore()
const localeStore = useLocaleStore()
const { t } = useI18n()

const face = computed<'console' | 'voice'>(() => (route.meta.face === 'voice' ? 'voice' : 'console'))

const showActions = computed(() => face.value === 'voice')
const showAccount = computed(() => voice.me.enabled)

function isCurrent(row: NavRow): boolean {
  return row.to !== undefined && route.name === row.to
}

const groups = computed<NavGroup[]>(() =>
  buildNavGroups(router.getRoutes(), (name) => router.hasRoute(name))
)

const crumb = computed<{ group: string; label: string } | null>(() => {
  const m = route.meta as unknown as Partial<NavMeta>
  if (!m.navGroup || !m.navKey) return null
  return { group: t(`nav.group.${m.navGroup}`), label: t(m.navKey) }
})

const narrow = ref(false)
let mql: MediaQueryList | null = null

function syncNarrow(event: MediaQueryList | MediaQueryListEvent): void {
  narrow.value = event.matches
  if (!narrow.value) shell.closeDrawer()
}

const profileOptions = ['prod', 'dev'].map((value) => ({ value, label: value }))

function onProfileChange(event: Event): void {
  const select = event.target as HTMLSelectElement
  consoleStore.selectProfile(select.value)
}

function onClusterChange(event: Event): void {
  const select = event.target as HTMLSelectElement
  void clusterStore.switchTo(select.value).then((ok) => {
    if (!ok) select.value = clusterStore.current
  })
}

const healthDot = computed<'ok' | 'warn' | 'bad'>(() => {
  const status = consoleStore.status
  if (!status) return 'warn'
  return status.pipeline === 'ok' ? 'ok' : 'bad'
})

const healthText = computed(() => {
  const status = consoleStore.status
  if (!status) return consoleStore.statusError || t('shell.notConnected')
  return status.pipeline === 'ok' ? t('shell.healthOk') : t('shell.pipelineUnreachable')
})

const versionText = computed(() => {
  const version = consoleStore.status?.version
  return version === null || version === undefined ? 'v1.0.0' : `v${version}`
})

watch(
  face,
  () => consoleStore.startPolling(),
  { immediate: true }
)

watch(
  () => route.name,
  (name) => {
    if (!name || typeof name !== 'string') return
    if (!resolveView(name)) return

    const routeMeta = route.meta as unknown as Partial<NavMeta>
    const title = routeMeta.navKey ? t(routeMeta.navKey) : name
    tabs.openTab({
      name,
      title,
      face: face.value,
      navKey: routeMeta.navKey,
      closable: name !== 'overview'
    })
  },
  { immediate: true }
)

watch(
  () => localeStore.locale,
  () => {
    for (const tab of tabs.tabs) {
      if (tab.navKey) {
        tabs.setTabTitle(tab.name, t(tab.navKey))
      }
    }
  }
)

onMounted(() => {
  void clusterStore.load()
  mql = window.matchMedia(`(max-width: ${DRAWER_BREAKPOINT - 1}px)`)
  syncNarrow(mql)
  mql.addEventListener('change', syncNarrow)
  document.addEventListener('pointerdown', onDocumentPointerDown)
  document.addEventListener('keydown', onDocumentKeydown)
})

onBeforeUnmount(() => {
  mql?.removeEventListener('change', syncNarrow)
  document.removeEventListener('pointerdown', onDocumentPointerDown)
  document.removeEventListener('keydown', onDocumentKeydown)
  consoleStore.stopPolling()
})

const openSubMenus = ref<Set<string>>(new Set())

function isSubMenuOpen(row: NavRow): boolean {
  if (!row.children?.length) return false
  // 当前路由命中子项时自动展开父菜单
  const hit = route.name && row.children.some((c) => c.to === route.name)
  if (hit && !openSubMenus.value.has(row.key)) openSubMenus.value.add(row.key)
  return openSubMenus.value.has(row.key)
}

function toggleSubMenu(row: NavRow): void {
  if (!row.children?.length) return
  if (openSubMenus.value.has(row.key)) openSubMenus.value.delete(row.key)
  else openSubMenus.value.add(row.key)
}

function onNavClick(row: NavRow): void {
  if (row.to) {
    void router.push({ name: row.to })
  }
  shell.closeDrawer()
  void nextTick(focusMain)
}

const mainRef = ref<HTMLElement | null>(null)
const navRef = ref<HTMLElement | null>(null)
const burgerRef = ref<HTMLButtonElement | null>(null)
const tabListRef = ref<HTMLElement | null>(null)
const contextMenuRef = ref<HTMLElement | null>(null)
let contextMenuTrigger: HTMLElement | null = null

watch(() => shell.drawerOpen, (open) => {
  if (!open || !narrow.value) return
  void nextTick(() => {
    const target = navRef.value?.querySelector<HTMLElement>(
      'a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])'
    )
    target?.focus()
  })
})

function tabId(name: string): string {
  return `shell-tab-${name}`
}

function tabPanelId(name: string): string {
  return `shell-panel-${name}`
}

function focusMain(): void {
  mainRef.value?.focus()
}

function onTabClick(name: string): void {
  void router.push({ name })
}

function onTabRemove(name: string): void {
  const tab = tabs.tabs.find((item) => item.name === name)
  if (!tab || !tab.closable) return
  tabs.closeTab(name)
  if (name === route.name && tabs.activeTab !== name) {
    void router.push({ name: tabs.activeTab })
  }
}

async function focusTab(name?: string): Promise<void> {
  await nextTick()
  const buttons = tabListRef.value?.querySelectorAll<HTMLButtonElement>('[role="tab"]')
  if (!buttons?.length) return
  const target = name
    ? Array.from(buttons).find((button) => button.dataset.tabName === name)
    : Array.from(buttons).find((button) => button.dataset.tabName === tabs.activeTab)
  ;(target ?? buttons[0]).focus()
}

function onTabKeydown(event: KeyboardEvent, index: number, tab: TabItem): void {
  if (event.key === 'ContextMenu' || (event.key === 'F10' && event.shiftKey)) {
    event.preventDefault()
    const trigger = event.currentTarget instanceof HTMLElement ? event.currentTarget : null
    const rect = trigger?.getBoundingClientRect()
    const position = rect
      ? contextMenuPosition(
          { left: rect.left, bottom: rect.bottom },
          { width: window.innerWidth, height: window.innerHeight }
        )
      : { x: 8, y: 8 }
    openContextMenu(tab, position.x, position.y, trigger)
    return
  }

  if (event.key === 'Delete' || event.key === 'Backspace') {
    if (tab.closable) {
      event.preventDefault()
      onTabRemove(tab.name)
      void focusTab()
    }
    return
  }

  const buttons = tabListRef.value?.querySelectorAll<HTMLButtonElement>('[role="tab"]')
  if (!buttons?.length) return

  const nextIndex = nextRovingIndex(index, buttons.length, event.key)
  if (nextIndex === null) return

  event.preventDefault()
  const nextButton = buttons[nextIndex]
  const nextName = nextButton?.dataset.tabName
  nextButton?.focus()
  if (nextName && nextName !== tab.name) onTabClick(nextName)
}

const contextMenu = ref<{ visible: boolean; x: number; y: number; tab: TabItem | null }>({
  visible: false, x: 0, y: 0, tab: null
})

function getEnabledContextMenuItems(): HTMLButtonElement[] {
  return Array.from(contextMenuRef.value?.querySelectorAll<HTMLButtonElement>('[role="menuitem"]') ?? []).filter(
    (item) => !item.disabled
  )
}

async function focusContextMenuItem(): Promise<void> {
  await nextTick()
  getEnabledContextMenuItems()[0]?.focus()
}

function openContextMenu(tab: TabItem, x: number, y: number, trigger: HTMLElement | null): void {
  contextMenuTrigger = trigger
  contextMenu.value = { visible: true, x, y, tab }
  void focusContextMenuItem()
}

function onTabContextMenu(event: MouseEvent, tab: TabItem): void {
  event.preventDefault()
  const current = event.currentTarget instanceof HTMLElement ? event.currentTarget : null
  const trigger = current?.querySelector<HTMLElement>('[role="tab"]') ?? current
  openContextMenu(tab, event.clientX, event.clientY, trigger)
}

async function restoreContextMenuFocus(): Promise<void> {
  await nextTick()
  if (contextMenuTrigger && document.contains(contextMenuTrigger)) {
    const target = contextMenuTrigger.matches('[role="tab"]')
      ? contextMenuTrigger
      : contextMenuTrigger.querySelector<HTMLElement>('[role="tab"]')
    target?.focus()
  } else {
    await focusTab()
  }
  contextMenuTrigger = null
}

function closeContextMenu(restoreFocus = false): void {
  contextMenu.value = { visible: false, x: 0, y: 0, tab: null }
  if (restoreFocus) void restoreContextMenuFocus()
}

function onContextMenuKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') {
    event.preventDefault()
    closeContextMenu(true)
    return
  }

  const items = getEnabledContextMenuItems()
  if (!items.length) return
  const currentIndex = items.indexOf(document.activeElement as HTMLButtonElement)
  const nextIndex = nextRovingIndex(currentIndex, items.length, event.key)
  if (nextIndex === null) return

  event.preventDefault()
  items[nextIndex]?.focus()
}

function onDocumentPointerDown(event: PointerEvent): void {
  if (!contextMenu.value.visible) return
  if (contextMenuRef.value?.contains(event.target as Node)) return
  closeContextMenu()
}

function onDocumentKeydown(event: KeyboardEvent): void {
  if (event.key !== 'Escape' || !shell.drawerOpen) return
  shell.closeDrawer()
  burgerRef.value?.focus()
}

function ctxCloseTab(): void {
  if (contextMenu.value.tab) {
    onTabRemove(contextMenu.value.tab.name)
  }
  closeContextMenu(true)
}

function ctxCloseOthers(): void {
  if (contextMenu.value.tab) {
    tabs.closeOtherTabs(contextMenu.value.tab.name)
    void router.push({ name: tabs.activeTab })
  }
  closeContextMenu(true)
}

function ctxCloseAll(): void {
  tabs.closeAllTabs()
  void router.push({ name: tabs.activeTab })
  closeContextMenu(true)
}

function onHistoryClick(): void {
  if (voice.historyOpen) voice.closeHistory()
  else shell.openOverlay('history')
}

function toggleLocale(): void {
  localeStore.setLocale(localeStore.locale === 'zh-CN' ? 'en-US' : 'zh-CN')
}

function signOut(): void {
  auth.logout()
  void router.replace({ name: 'login' })
}

const asyncViewCache = new Map<string, ReturnType<typeof defineAsyncComponent>>()

function getAsyncView(name: string): ReturnType<typeof defineAsyncComponent> | null {
  if (asyncViewCache.has(name)) return asyncViewCache.get(name)!
  const loader = resolveView(name)
  if (!loader) return null
  const comp = defineAsyncComponent(loader)
  asyncViewCache.set(name, comp)
  return comp
}
</script>

<template>
  <div class="shell" :data-face="face" :class="{ 'is-collapsed': shell.siderCollapsed }">
    <a class="shell__skip" href="#shell-main" @click.prevent="focusMain">{{ t('shell.skipToContent') }}</a>

    <nav id="shell-nav" ref="navRef" class="shell__nav" :class="{ 'is-open': shell.drawerOpen }" :aria-label="t('shell.mainNav')">
      <div class="shell__brand">
        <span class="shell__brand-mark" aria-hidden="true">S2S</span>
        <span class="shell__brand-text">
          <span class="shell__brand-name">{{ t('shell.brandName') }}</span>
          <span class="shell__brand-sub">{{ t('shell.brandSub') }}</span>
        </span>
      </div>

      <template v-for="(group, gi) in groups" :key="group.key">
        <div class="shell__nav-label" :class="{ 'is-first': gi === 0 }">{{ t(`nav.group.${group.key}`) }}</div>

        <template v-for="row in group.rows" :key="row.key">
          <button
            v-if="!row.children?.length"
            class="nav"
            type="button"
            :aria-current="isCurrent(row) ? 'true' : undefined"
            :title="t(row.labelKey)"
            @click="onNavClick(row)"
          >
            <svg class="nav__icon" width="17" height="17" viewBox="0 0 24 24" aria-hidden="true">
              <use :href="`#i-${row.icon}`" />
            </svg>
            <span>{{ t(row.labelKey) }}</span>
          </button>
          <div v-else class="nav-sub">
            <button
              class="nav nav-sub__parent"
              type="button"
              :aria-current="isCurrent(row) || row.children.some((c) => isCurrent(c)) ? 'true' : undefined"
              :aria-expanded="isSubMenuOpen(row) ? 'true' : 'false'"
              :title="t(row.labelKey)"
              @click="toggleSubMenu(row); onNavClick(row)"
            >
              <svg class="nav__icon" width="17" height="17" viewBox="0 0 24 24" aria-hidden="true">
                <use :href="`#i-${row.icon}`" />
              </svg>
              <span>{{ t(row.labelKey) }}</span>
              <svg class="nav-sub__chevron" :class="{ 'is-open': isSubMenuOpen(row) }" width="12" height="12" viewBox="0 0 24 24" aria-hidden="true">
                <path d="M9 18l6-6-6-6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </button>
            <div v-if="isSubMenuOpen(row)" class="nav-sub__children" role="list">
              <button
                v-for="child in row.children"
                :key="child.key"
                class="nav nav-sub__child"
                type="button"
                role="listitem"
                :aria-current="isCurrent(child) ? 'true' : undefined"
                :title="t(child.labelKey)"
                @click="onNavClick(child)"
              >
                <svg class="nav__icon" width="15" height="15" viewBox="0 0 24 24" aria-hidden="true">
                  <use :href="`#i-${child.icon}`" />
                </svg>
                <span>{{ t(child.labelKey) }}</span>
              </button>
            </div>
          </div>
        </template>
      </template>

      <div class="shell__side-foot">{{ t('shell.sideFoot') }}</div>
    </nav>

    <header class="shell__top">
      <button
        ref="burgerRef"
        class="shell__burger"
        type="button"
        :aria-label="t('shell.toggleNavigation')"
        aria-controls="shell-nav"
        :aria-expanded="shell.drawerOpen"
        @click="shell.drawerOpen = !shell.drawerOpen"
      >
        <span /><span /><span />
      </button>

      <span v-if="crumb" class="shell__crumb">{{ crumb.group }} › <b>{{ crumb.label }}</b></span>

      <span class="shell__spacer" />

      <div v-if="showActions" id="shell-actions" class="shell__actions">
        <AccountWidget v-if="showAccount" :me="voice.me" @limit="shell.openLimit()" />
        <button class="v-icon" :title="t('shell.tools')" :aria-label="t('shell.tools')" @click="shell.openOverlay('tools')">
          <svg class="v-i" viewBox="0 0 24 24" aria-hidden="true"><use href="#i-wrench" /></svg>
        </button>
        <button
          class="v-icon"
          :title="t('shell.conversationHistory')"
          :aria-label="t('shell.conversationHistory')"
          :aria-expanded="voice.historyOpen"
          @click="onHistoryClick()"
        >
          <svg class="v-i" viewBox="0 0 24 24" aria-hidden="true"><use href="#i-chat" /></svg>
          <span v-if="voice.unread" class="v-badge" aria-hidden="true" />
        </button>
        <button class="v-icon" :title="t('shell.settings')" :aria-label="t('shell.settings')" @click="shell.openOverlay('settings')">
          <svg class="v-i" viewBox="0 0 24 24" aria-hidden="true"><use href="#i-gear" /></svg>
        </button>
      </div>

      <label class="shell__pill shell__pill--cluster">
        <span class="shell__pill-label">{{ t('shell.cluster') }}</span>
        <select :value="clusterStore.current" :aria-label="t('shell.cluster')" @change="onClusterChange">
          <option v-for="row in clusterStore.rows" :key="row.name" :value="row.name">{{ row.name }}</option>
        </select>
      </label>

      <label class="shell__pill shell__pill--profile">
        <span class="shell__pill-label">{{ t('shell.profile') }}</span>
        <select :value="consoleStore.profile" :aria-label="t('shell.profile')" @change="onProfileChange">
          <option v-for="opt in profileOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
        </select>
      </label>

      <span class="shell__pill shell__pill--health" :title="healthText">
        <span class="shell__dot" :class="`is-${healthDot}`" aria-hidden="true" />
        <span class="shell__health-text">{{ healthText }}</span>
      </span>

      <span class="shell__pill shell__pill--mono shell__pill--version">{{ versionText }}</span>

      <button
        class="shell__collapse"
        type="button"
        :aria-label="t('shell.toggleSidebar')"
        :aria-pressed="shell.siderCollapsed ? 'true' : 'false'"
        :title="shell.siderCollapsed ? t('shell.expandSider') : t('shell.collapseSider')"
        @click="shell.toggleSider()"
      >
        {{ shell.siderCollapsed ? '»' : '«' }}
      </button>

      <button
        class="shell__pill shell__lang"
        type="button"
        :aria-label="t('shell.language')"
        :title="t('shell.language')"
        @click="toggleLocale"
      >
        {{ localeStore.locale === 'zh-CN' ? 'English' : '中文' }}
      </button>

      <span class="shell__user">
        <span class="shell__user-name">{{ auth.user?.username }}</span>
        <span class="shell__user-sep" aria-hidden="true">·</span>
        <span class="shell__user-role">{{ auth.user?.role }}</span>
      </span>
      <a-button type="link" size="small" @click="signOut">{{ t('shell.signOut') }}</a-button>
    </header>

    <main
      id="shell-main"
      ref="mainRef"
      class="shell__main"
      tabindex="-1"
      @click="closeContextMenu()"
      @contextmenu.self="closeContextMenu()"
    >
      <div v-if="tabs.tabs.length > 0" class="shell__tabs">
        <div
          ref="tabListRef"
          class="shell__tabs-scroll"
          role="tablist"
          :aria-label="t('shell.openedTabs')"
        >
          <div
            v-for="(tab, index) in tabs.tabs"
            :key="tab.name"
            class="shell__tab"
            :class="{ 'is-active': tab.name === tabs.activeTab, 'is-closable': tab.closable }"
            role="presentation"
            @contextmenu="onTabContextMenu($event, tab)"
          >
            <button
              :id="tabId(tab.name)"
              type="button"
              role="tab"
              class="shell__tab-label shell__tab-trigger"
              :data-tab-name="tab.name"
              :aria-selected="tab.name === tabs.activeTab ? 'true' : 'false'"
              :aria-controls="tabPanelId(tab.name)"
              :tabindex="tab.name === tabs.activeTab ? 0 : -1"
              @click="onTabClick(tab.name)"
              @keydown="onTabKeydown($event, index, tab)"
            >
              {{ tab.title }}
            </button>
            <button
              v-if="tab.closable"
              type="button"
              class="shell__tab-close"
              :aria-label="`${t('shell.closeTab')}: ${tab.title}`"
              :title="t('shell.closeTab')"
              tabindex="-1"
              @click.stop="onTabRemove(tab.name)"
            >
              ×
            </button>
          </div>
        </div>
        <div class="shell__tabs-actions" role="group" :aria-label="t('shell.tabActions')">
          <button
            class="shell__tabs-btn"
            type="button"
            :title="t('shell.closeOtherTabs')"
            :aria-label="t('shell.closeOtherTabs')"
            :disabled="tabs.tabs.filter(tab => tab.closable).length === 0"
            @click="ctxCloseOthers"
          >
            {{ t('shell.closeOtherTabs') }}
          </button>
          <button
            class="shell__tabs-btn"
            type="button"
            :title="t('shell.closeAllTabs')"
            :aria-label="t('shell.closeAllTabs')"
            :disabled="tabs.tabs.filter(tab => tab.closable).length === 0"
            @click="ctxCloseAll"
          >
            {{ t('shell.closeAllTabs') }}
          </button>
        </div>
      </div>

      <div class="shell__content" :class="shellContentClass(route.name)">
        <div
          v-for="tab in tabs.tabs"
          v-show="tab.name === tabs.activeTab"
          :id="tabPanelId(tab.name)"
          :key="tab.name"
          class="shell__view"
          role="tabpanel"
          :aria-labelledby="tabId(tab.name)"
          :aria-label="t('shell.tabPanel')"
          tabindex="-1"
        >
          <component
            :is="getAsyncView(tab.name)!"
            v-if="getAsyncView(tab.name)"
          />
          <a-empty v-else :description="t('shell.selectMenuPrompt')" />
        </div>
      </div>
    </main>

    <Teleport to="body">
      <div
        v-if="contextMenu.visible && contextMenu.tab"
        ref="contextMenuRef"
        class="shell__ctx-menu"
        role="menu"
        :aria-label="t('shell.tabContextMenu')"
        :style="{ left: contextMenu.x + 'px', top: contextMenu.y + 'px' }"
        @click.stop
        @keydown="onContextMenuKeydown"
      >
        <button
          class="shell__ctx-item"
          type="button"
          role="menuitem"
          tabindex="-1"
          :disabled="!contextMenu.tab.closable"
          @click="ctxCloseTab"
        >
          {{ t('shell.closeThisTab') }}
        </button>
        <button
          class="shell__ctx-item"
          type="button"
          role="menuitem"
          tabindex="-1"
          @click="ctxCloseOthers"
        >
          {{ t('shell.closeOtherTabsMenu') }}
        </button>
        <button
          class="shell__ctx-item"
          type="button"
          role="menuitem"
          tabindex="-1"
          @click="ctxCloseAll"
        >
          {{ t('shell.closeAllTabsMenu') }}
        </button>
      </div>
    </Teleport>

    <div v-if="shell.drawerOpen" class="shell__scrim" @click="shell.closeDrawer()" />

    <PToast />
  </div>
</template>

<style scoped lang="less">
.shell {
  background: var(--s2s-color-bg);
  color: var(--s2s-color-text);
  display: grid;
  grid-template-areas:
    'nav top'
    'nav main';
  grid-template-columns: 236px minmax(0, 1fr);
  grid-template-rows: 56px minmax(0, 1fr);
  height: 100%;
  overflow: hidden;
  position: relative;
  transition: grid-template-columns 160ms ease;

  &__skip {
    background: var(--s2s-color-accent);
    border-radius: 0 0 6px 0;
    color: #fff;
    left: 0;
    padding: 8px 14px;
    position: absolute;
    top: -48px;
    transition: top 160ms ease;
    z-index: 100;

    &:focus,
    &:focus-visible {
      color: #fff;
      outline: 2px solid var(--s2s-color-text);
      outline-offset: -2px;
      top: 0;
    }
  }

  &__main {
    grid-area: main;
    display: flex;
    flex-direction: column;
    min-height: 0;
    min-width: 0;
    overflow: hidden;

    &:focus {
      outline: none;
    }

    &:focus-visible {
      outline: 2px solid var(--s2s-color-accent);
      outline-offset: -2px;
    }
  }

  &__top {
    align-items: center;
    background: var(--s2s-color-surface);
    border-bottom: 1px solid var(--s2s-color-border);
    display: flex;
    gap: 12px;
    grid-area: top;
    height: 56px;
    min-width: 0;
    padding: 0 20px;
    position: relative;
    z-index: 20;
  }

  &__crumb {
    color: var(--s2s-color-muted);
    font-size: 13px;
    max-width: 30vw;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;

    b {
      color: var(--s2s-color-text);
      font-weight: 600;
    }
  }

  &__burger {
    align-items: center;
    background: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    color: var(--s2s-color-muted);
    cursor: pointer;
    display: none;
    flex-direction: column;
    gap: 4px;
    padding: 6px 4px;

    &:hover {
      background: var(--s2s-color-surface-2);
      color: var(--s2s-color-text);
    }

    &:focus-visible {
      outline: 2px solid var(--s2s-color-accent);
      outline-offset: 2px;
    }

    span {
      background: currentColor;
      display: block;
      height: 2px;
      width: 18px;
    }
  }

  &__brand {
    align-items: center;
    display: flex;
    flex: none;
    gap: 10px;
    padding: 18px 16px 12px;
    white-space: nowrap;
  }

  &__brand-mark {
    align-items: center;
    background: linear-gradient(135deg, var(--s2s-color-accent), var(--s2s-color-purple));
    border-radius: 8px;
    color: #fff;
    display: flex;
    flex: none;
    font-size: 13px;
    font-weight: 700;
    height: 30px;
    justify-content: center;
    width: 30px;
  }

  &__brand-text {
    display: flex;
    flex-direction: column;
    line-height: normal;
  }

  &__brand-name {
    font-size: 14px;
    font-weight: 650;
    letter-spacing: 0.02em;
  }

  &__brand-sub {
    color: var(--s2s-color-muted);
    font-size: 11px;
  }

  &__pill {
    align-items: center;
    background: var(--s2s-color-surface-2);
    border: 1px solid var(--s2s-color-border-strong);
    border-radius: 999px;
    color: var(--s2s-color-muted);
    cursor: default;
    display: inline-flex;
    flex: none;
    font-size: 12px;
    gap: 6px;
    padding: 4px 10px;
    transition: border-color 0.15s ease, box-shadow 0.15s ease;

    &:focus-within {
      border-color: var(--s2s-color-accent);
      box-shadow: 0 0 0 2px var(--s2s-color-accent-soft);
    }

    select {
      background: transparent;
      border: 0;
      color: var(--s2s-color-text);
      cursor: pointer;
      font: inherit;
      outline: none;

      &:focus-visible {
        outline: none;
      }

      option {
        color: var(--s2s-color-bg);
      }
    }

    &--mono {
      font-family: var(--s2s-font-mono);
    }
  }

  &__dot {
    border-radius: 50%;
    flex: none;
    height: 8px;
    width: 8px;

    &.is-ok { background: var(--s2s-color-success); }
    &.is-warn { background: var(--s2s-color-warning); }
    &.is-bad { background: var(--s2s-color-danger); }
  }

  &__spacer { flex: 1; }

  &__actions {
    align-items: center;
    display: flex;
    gap: 8px;
    min-height: 32px;
  }

  &__collapse {
    background: transparent;
    border: 0;
    color: var(--s2s-color-muted);
    cursor: pointer;
    flex: none;
    font-size: 14px;
    line-height: 1;
    padding: 4px 8px;
    border-radius: 6px;

    &:hover {
      background: var(--s2s-color-surface-2);
      color: var(--s2s-color-text);
    }

    &:focus-visible {
      outline: 2px solid var(--s2s-color-accent);
      outline-offset: 2px;
    }
  }

  &__user {
    color: var(--s2s-color-muted);
    font-size: 12px;
  }

  &__lang {
    cursor: pointer;
    color: var(--s2s-color-text);
    font-weight: 600;
    transition: border-color 0.15s, color 0.15s;

    &:hover {
      border-color: var(--s2s-color-accent);
      color: var(--s2s-color-accent);
    }
  }

  &__nav {
    background: var(--s2s-color-surface);
    border-right: 1px solid var(--s2s-color-border);
    display: flex;
    flex-direction: column;
    grid-area: nav;
    min-width: 0;
    overflow: auto;
  }

  &__link {
    color: var(--s2s-color-muted);
    display: block;
    font-size: 12px;
    margin: 10px 8px 12px;
    padding: 8px 10px;
  }

  &__nav-label {
    color: var(--s2s-color-faint);
    flex: none;
    font-size: 11px;
    letter-spacing: 0.12em;
    padding: 6px 10px 4px;
    text-transform: uppercase;
    white-space: nowrap;

    &:not(.is-first) { margin-top: 10px; }
    &.is-first { padding-top: 16px; }
  }

  &__side-foot {
    border-top: 1px solid var(--s2s-color-border);
    color: var(--s2s-color-faint);
    flex: none;
    font-size: 11px;
    line-height: 1.7;
    margin-top: auto;
    padding: 12px 16px;
    white-space: pre-line;
  }

  &__tabs {
    align-items: center;
    background: var(--s2s-color-surface);
    border-bottom: 1px solid var(--s2s-color-border);
    display: flex;
    flex: none;
    gap: 0;
    min-height: 38px;
    padding: 0 12px;
  }

  &__tabs-scroll {
    display: flex;
    flex: 1;
    gap: 2px;
    overflow-x: auto;
    overflow-y: hidden;
    scrollbar-width: thin;

    &::-webkit-scrollbar { height: 3px; }
    &::-webkit-scrollbar-thumb { background: var(--s2s-color-border); border-radius: 3px; }
  }

  &__tabs-actions {
    display: flex;
    flex: none;
    gap: 4px;
    margin-left: 8px;
    padding-left: 8px;
    border-left: 1px solid var(--s2s-color-border);
  }

  &__tabs-btn {
    background: transparent;
    border: 1px solid var(--s2s-color-border);
    border-radius: 4px;
    color: var(--s2s-color-muted);
    cursor: pointer;
    font-size: 11px;
    padding: 2px 8px;
    white-space: nowrap;
    transition: color 0.15s, border-color 0.15s, background 0.15s;

    &:hover:not(:disabled) {
      border-color: var(--s2s-color-accent);
      color: var(--s2s-color-accent);
      background: var(--s2s-color-accent-soft);
    }

    &:focus-visible {
      outline: 2px solid var(--s2s-color-accent);
      outline-offset: 2px;
    }

    &:disabled {
      cursor: not-allowed;
      opacity: 0.4;
    }
  }

  &__tab {
    align-items: center;
    background: var(--s2s-color-bg);
    border: 1px solid var(--s2s-color-border);
    border-radius: 4px 4px 0 0;
    border-bottom: none;
    cursor: pointer;
    display: inline-flex;
    flex: none;
    gap: 6px;
    padding: 6px 10px;
    position: relative;
    transition: background 0.15s, color 0.15s;
    user-select: none;
    white-space: nowrap;

    &:hover {
      background: var(--s2s-color-surface-2);

      .shell__tab-close {
        opacity: 1;
      }
    }

    &.is-active {
      background: var(--s2s-color-surface);
      color: var(--s2s-color-accent);
      border-color: var(--s2s-color-accent);

      .shell__tab-label {
        font-weight: 600;
      }

      &::after {
        content: '';
        position: absolute;
        bottom: -1px;
        left: 0;
        right: 0;
        height: 1px;
        background: var(--s2s-color-surface);
      }
    }
  }

  &__tab-label {
    font-size: 12px;
    line-height: 1;
  }

  &__tab-trigger {
    appearance: none;
    background: transparent;
    border: 0;
    border-radius: 3px;
    color: inherit;
    cursor: pointer;
    font: inherit;
    margin: 0;
    max-width: 220px;
    overflow: hidden;
    padding: 0;
    text-align: left;
    text-overflow: ellipsis;
    white-space: nowrap;

    &:focus-visible {
      outline: 2px solid var(--s2s-color-accent);
      outline-offset: 2px;
    }
  }

  &__tab-close {
    align-items: center;
    appearance: none;
    background: transparent;
    border: 0;
    border-radius: 50%;
    color: var(--s2s-color-muted);
    cursor: pointer;
    display: inline-flex;
    flex: none;
    font-size: 14px;
    height: 18px;
    justify-content: center;
    line-height: 1;
    opacity: 0.5;
    padding: 0;
    transition: background 0.15s, color 0.15s, opacity 0.15s;
    width: 18px;

    &:hover {
      background: var(--s2s-color-danger);
      color: #fff;
      opacity: 1;
    }

    &:focus-visible {
      opacity: 1;
      outline: 2px solid var(--s2s-color-accent);
      outline-offset: 1px;
    }
  }

  &__content {
    flex: 1;
    min-height: 0;
    min-width: 0;
    overflow: auto;
  }

  &__view {
    height: 100%;
    width: 100%;
  }

  &__ctx-menu {
    background: var(--s2s-color-surface);
    border: 1px solid var(--s2s-color-border);
    border-radius: 6px;
    box-shadow: 0 4px 12px rgba(0, 0, 0, 0.25);
    display: flex;
    flex-direction: column;
    gap: 2px;
    padding: 4px;
    position: fixed;
    z-index: 9999;
    min-width: 160px;
    max-width: min(240px, calc(100vw - 16px));
    max-height: calc(100vh - 16px);
    overflow-y: auto;
  }

  &__ctx-item {
    background: transparent;
    border: 0;
    border-radius: 4px;
    color: var(--s2s-color-text);
    cursor: pointer;
    font-size: 12px;
    padding: 6px 10px;
    text-align: left;
    transition: background 0.1s;

    &:hover:not(:disabled),
    &:focus-visible {
      background: var(--s2s-color-surface-2);
      outline: 2px solid var(--s2s-color-accent);
      outline-offset: -2px;
    }

    &:disabled {
      color: var(--s2s-color-faint);
      cursor: not-allowed;
    }
  }

  &__scrim { display: none; }
}

.shell.is-collapsed {
  grid-template-columns: 56px minmax(0, 1fr);
}

.shell.is-collapsed .shell__nav-label,
.shell.is-collapsed .shell__link,
.shell.is-collapsed .shell__brand-text,
.shell.is-collapsed .shell__side-foot,
.shell.is-collapsed .shell__nav .nav span {
  display: none;
}

.shell.is-collapsed .shell__brand {
  justify-content: center;
  padding-left: 0;
  padding-right: 0;
}

.shell.is-collapsed .shell__nav .nav {
  justify-content: center;
  padding-left: 0;
  padding-right: 0;
}

.shell__nav .nav {
  align-items: center;
  background: none;
  border: 0;
  border-radius: var(--s2s-radius-sm);
  color: var(--s2s-color-muted);
  cursor: pointer;
  display: flex;
  flex: none;
  gap: 10px;
  margin: 0 8px 2px;
  padding: 9px 10px;
  text-align: left;
  transition: background 0.15s, color 0.15s;
  width: calc(100% - 16px);

  &:hover {
    background: var(--s2s-color-surface-2);
    color: var(--s2s-color-text);
  }

  &[aria-current='true'] {
    background: var(--s2s-color-accent-soft);
    color: var(--s2s-color-accent);
  }

  span {
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
}

.shell__nav .nav__icon {
  flex: 0 0 17px;
  height: 17px;
  width: 17px;
}

/* ---- sub-menu (ops 组下「部署参数」嵌套 KV 探测) ---- */
.nav-sub {
  display: flex;
  flex-direction: column;
}

.nav-sub__parent {
  justify-content: space-between;
  padding-right: 6px;

  & .nav__icon {
    flex: 0 0 17px;
  }

  span {
    flex: 1;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }
}

.nav-sub__chevron {
  flex: none;
  transition: transform 0.18s ease;

  &.is-open {
    transform: rotate(90deg);
  }
}

.nav-sub__children {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding-left: 14px;
}

.nav-sub__child {
  font-size: 12px;
  margin: 0 8px 0 0;
  padding: 7px 10px;

  .nav__icon {
    flex: 0 0 15px;
    height: 15px;
    width: 15px;
    opacity: 0.8;
  }
}

.shell[data-face='console'] .shell__content {
  padding: 22px 26px 60px;
}

.shell[data-face='voice'] .shell__content {
  overflow: hidden;
  padding: 0;
}

@media (max-width: 1440px) {
  .shell__top {
    gap: 10px;
    padding: 0 16px;
  }

  .shell__crumb {
    max-width: 24vw;
  }
}

@media (max-width: 1280px) {
  .shell__pill--version {
    display: none;
  }

  .shell__crumb {
    max-width: 20vw;
  }
}

@media (max-width: 1100px) {
  .shell__pill-label,
  .shell__user-role,
  .shell__user-sep {
    display: none;
  }

  .shell__user {
    font-size: 11px;
  }

  .shell__tab-trigger {
    max-width: 168px;
  }
}

@media (max-width: 979px) {
  .shell {
    grid-template-areas:
      'top'
      'main';
    grid-template-columns: minmax(0, 1fr);
  }

  .shell__top {
    gap: 8px;
    overflow-x: auto;
    overflow-y: hidden;
    scrollbar-width: none;

    &::-webkit-scrollbar {
      display: none;
    }
  }

  .shell__burger {
    display: inline-flex;
    flex: none;
    position: sticky;
    left: 0;
    background: var(--s2s-color-surface);
  }

  .shell__collapse { display: none; }
  .shell__crumb { display: none; }
  .shell__health-text { display: none; }
  .shell__user { display: none; }

  .shell__pill--cluster select,
  .shell__pill--profile select {
    max-width: 112px;
    text-overflow: ellipsis;
  }

  .shell__nav {
    bottom: 0;
    left: 0;
    position: absolute;
    top: 0;
    transform: translateX(-100%);
    transition: transform 160ms ease;
    width: min(236px, 82vw);
    z-index: 30;
  }

  .shell__nav.is-open {
    box-shadow: 24px 0 40px rgba(0, 0, 0, 0.45);
    transform: none;
  }

  .shell.is-collapsed {
    grid-template-columns: minmax(0, 1fr);
  }

  .shell__scrim {
    background: rgba(4, 6, 12, 0.55);
    display: block;
    inset: 0;
    position: absolute;
    z-index: 25;
  }

  .shell[data-face='console'] .shell__content {
    padding: 16px 14px 48px;
  }

  .shell__tabs {
    padding: 0 8px;
  }

  .shell__tabs-actions {
    display: none;
  }

  .shell__tab-trigger {
    max-width: 42vw;
  }
}

@media (max-width: 480px) {
  .shell__top {
    padding: 0 10px;
  }

  .shell__pill {
    padding: 4px 8px;
  }

  .shell__pill--cluster select,
  .shell__pill--profile select {
    max-width: 92px;
  }

  .shell__lang {
    padding: 4px 8px;
  }

  .shell__tab-close {
    height: 22px;
    width: 22px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .shell,
  .shell__skip,
  .shell__nav,
  .shell__pill,
  .shell__tab,
  .shell__tab-close,
  .shell__tabs-btn,
  .shell__ctx-item {
    transition-duration: 0.01ms !important;
  }
}
</style>