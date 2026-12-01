<script setup lang="ts">
import { computed, defineAsyncComponent, onBeforeUnmount, onMounted, ref, watch } from 'vue'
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
import { shellContentClass } from './consoleLayout.viewmodel'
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
})

onBeforeUnmount(() => {
  mql?.removeEventListener('change', syncNarrow)
  consoleStore.stopPolling()
})

function onNavClick(row: NavRow): void {
  if (row.to) {
    void router.push({ name: row.to })
  }
  shell.closeDrawer()
}

function onTabClick(name: string): void {
  void router.push({ name })
}

function onTabRemove(name: string): void {
  const tab = tabs.tabs.find((t) => t.name === name)
  if (!tab || !tab.closable) return
  tabs.closeTab(name)
  if (name === route.name && tabs.activeTab !== name) {
    void router.push({ name: tabs.activeTab })
  }
}

const contextMenu = ref<{ visible: boolean; x: number; y: number; tab: TabItem | null }>({
  visible: false, x: 0, y: 0, tab: null
})

function onTabContextMenu(event: MouseEvent, tab: TabItem): void {
  event.preventDefault()
  contextMenu.value = { visible: true, x: event.clientX, y: event.clientY, tab }
}

function closeContextMenu(): void {
  contextMenu.value = { visible: false, x: 0, y: 0, tab: null }
}

function ctxCloseTab(): void {
  if (contextMenu.value.tab) {
    onTabRemove(contextMenu.value.tab.name)
  }
  closeContextMenu()
}

function ctxCloseOthers(): void {
  if (contextMenu.value.tab) {
    tabs.closeOtherTabs(contextMenu.value.tab.name)
    void router.push({ name: tabs.activeTab })
  }
  closeContextMenu()
}

function ctxCloseAll(): void {
  tabs.closeAllTabs()
  void router.push({ name: tabs.activeTab })
  closeContextMenu()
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
    <nav id="shell-nav" class="shell__nav" :class="{ 'is-open': shell.drawerOpen }" :aria-label="t('shell.mainNav')">
      <div class="shell__brand">
        <span class="shell__brand-mark" aria-hidden="true">S2S</span>
        <span class="shell__brand-text">
          <span class="shell__brand-name">{{ t('shell.brandName') }}</span>
          <span class="shell__brand-sub">{{ t('shell.brandSub') }}</span>
        </span>
      </div>

      <template v-for="(group, gi) in groups" :key="group.key">
        <div class="shell__nav-label" :class="{ 'is-first': gi === 0 }">{{ t(`nav.group.${group.key}`) }}</div>

        <button
          v-for="row in group.rows"
          :key="row.key"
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
      </template>

      <div class="shell__side-foot">{{ t('shell.sideFoot') }}</div>
    </nav>

    <header class="shell__top">
      <button
        class="shell__burger"
        type="button"
        aria-label="Toggle navigation"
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
        <button class="v-icon" title="Tools" aria-label="Tools" @click="shell.openOverlay('tools')">
          <svg class="v-i" viewBox="0 0 24 24" aria-hidden="true"><use href="#i-wrench" /></svg>
        </button>
        <button
          class="v-icon"
          title="Conversation history"
          aria-label="Conversation history"
          :aria-expanded="voice.historyOpen"
          @click="onHistoryClick()"
        >
          <svg class="v-i" viewBox="0 0 24 24" aria-hidden="true"><use href="#i-chat" /></svg>
          <span v-if="voice.unread" class="v-badge" aria-hidden="true" />
        </button>
        <button class="v-icon" title="Settings" aria-label="Settings" @click="shell.openOverlay('settings')">
          <svg class="v-i" viewBox="0 0 24 24" aria-hidden="true"><use href="#i-gear" /></svg>
        </button>
      </div>

      <label class="shell__pill">
        <span>{{ t('shell.cluster') }}</span>
        <select :value="clusterStore.current" :aria-label="t('shell.cluster')" @change="onClusterChange">
          <option v-for="row in clusterStore.rows" :key="row.name" :value="row.name">{{ row.name }}</option>
        </select>
      </label>

      <label class="shell__pill">
        <span>{{ t('shell.profile') }}</span>
        <select :value="consoleStore.profile" :aria-label="t('shell.profile')" @change="onProfileChange">
          <option v-for="opt in profileOptions" :key="opt.value" :value="opt.value">{{ opt.label }}</option>
        </select>
      </label>

      <span class="shell__pill">
        <span class="shell__dot" :class="`is-${healthDot}`" aria-hidden="true" />
        <span>{{ healthText }}</span>
      </span>

      <span class="shell__pill shell__pill--mono">{{ versionText }}</span>

      <button
        class="shell__collapse"
        type="button"
        aria-label="Toggle sidebar"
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

      <span class="shell__user">{{ auth.user?.username }} · {{ auth.user?.role }}</span>
      <a-button type="link" size="small" @click="signOut">{{ t('shell.signOut') }}</a-button>
    </header>

    <main class="shell__main" @click="closeContextMenu()" @contextmenu.self="closeContextMenu">
      <div v-if="tabs.tabs.length > 0" class="shell__tabs">
        <div class="shell__tabs-scroll">
          <div
            v-for="tab in tabs.tabs"
            :key="tab.name"
            class="shell__tab"
            :class="{ 'is-active': tab.name === tabs.activeTab, 'is-closable': tab.closable }"
            @click="onTabClick(tab.name)"
            @contextmenu="onTabContextMenu($event, tab)"
          >
            <span class="shell__tab-label">{{ tab.title }}</span>
            <span
              v-if="tab.closable"
              class="shell__tab-close"
              role="button"
              tabindex="0"
              aria-label="Close tab"
              @click.stop="onTabRemove(tab.name)"
              @keydown.enter.prevent="onTabRemove(tab.name)"
            >×</span>
          </div>
        </div>
        <div class="shell__tabs-actions">
          <button class="shell__tabs-btn" type="button" title="关闭其它标签" @click="ctxCloseOthers" :disabled="tabs.tabs.filter(t => t.closable).length === 0">关闭其它</button>
          <button class="shell__tabs-btn" type="button" title="关闭所有标签" @click="ctxCloseAll" :disabled="tabs.tabs.filter(t => t.closable).length === 0">关闭全部</button>
        </div>
      </div>

      <div class="shell__content" :class="shellContentClass(route.name)">
        <div v-for="tab in tabs.tabs" :key="tab.name" v-show="tab.name === tabs.activeTab" class="shell__view">
          <component
            v-if="getAsyncView(tab.name)"
            :is="getAsyncView(tab.name)!"
          />
          <a-empty v-else :description="t('shell.selectMenuPrompt')" />
        </div>
      </div>
    </main>

    <Teleport to="body">
      <div
        v-if="contextMenu.visible && contextMenu.tab"
        class="shell__ctx-menu"
        :style="{ left: contextMenu.x + 'px', top: contextMenu.y + 'px' }"
        @click.stop
      >
        <button
          class="shell__ctx-item"
          type="button"
          :disabled="!contextMenu.tab.closable"
          @click="ctxCloseTab"
        >关闭此标签</button>
        <button
          class="shell__ctx-item"
          type="button"
          @click="ctxCloseOthers"
        >关闭其它标签</button>
        <button
          class="shell__ctx-item"
          type="button"
          @click="ctxCloseAll"
        >关闭全部标签</button>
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

  &__main {
    grid-area: main;
    display: flex;
    flex-direction: column;
    min-height: 0;
    min-width: 0;
    overflow: hidden;
  }

  &__top {
    align-items: center;
    background: var(--s2s-color-surface);
    border-bottom: 1px solid var(--s2s-color-border);
    display: flex;
    gap: 12px;
    grid-area: top;
    height: 56px;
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
    border: 0;
    color: var(--s2s-color-muted);
    cursor: pointer;
    display: none;
    flex-direction: column;
    gap: 4px;
    padding: 6px 4px;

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

    select {
      background: transparent;
      border: 0;
      color: var(--s2s-color-text);
      cursor: pointer;
      font: inherit;
      outline: none;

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

  &__tab-close {
    border-radius: 50%;
    color: var(--s2s-color-muted);
    cursor: pointer;
    display: inline-flex;
    flex: none;
    font-size: 14px;
    height: 14px;
    justify-content: center;
    line-height: 1;
    opacity: 0.5;
    transition: background 0.15s, color 0.15s, opacity 0.15s;
    width: 14px;

    &:hover {
      background: var(--s2s-color-danger);
      color: #fff;
      opacity: 1;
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
    min-width: 140px;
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

    &:hover:not(:disabled) {
      background: var(--s2s-color-surface-2);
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

.shell[data-face='console'] .shell__content {
  padding: 22px 26px 60px;
}

.shell[data-face='voice'] .shell__content {
  overflow: hidden;
  padding: 0;
}

@media (max-width: 979px) {
  .shell {
    grid-template-areas:
      'top'
      'main';
    grid-template-columns: minmax(0, 1fr);
  }

  .shell__burger { display: inline-flex; }
  .shell__collapse { display: none; }

  .shell__nav {
    bottom: 0;
    left: 0;
    position: absolute;
    top: 0;
    transform: translateX(-100%);
    transition: transform 160ms ease;
    width: 236px;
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

  .shell__tabs-actions {
    display: none;
  }
}
</style>