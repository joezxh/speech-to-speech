import { createRouter, createWebHistory, type RouteRecordRaw } from 'vue-router'

import { pinia } from '@/stores'
import { useAuthStore } from '@/stores/auth'

// 导出这张表本身：`router.spec.ts`（Task 20 Step 20）用 `createMemoryHistory`
// 建一个不进浏览器的同构实例来断言 matched 链，不依赖 DOM。
export const routes: RouteRecordRaw[] = [
  {
    path: '/console/login',
    name: 'login',
    component: () => import('@/views/LoginView.vue')
  },
  {
    // 一个外壳统一导航：`/`（对话）与 `/console/*` 同属 `ConsoleLayout`，
    // 共用一套侧栏菜单与顶栏控件。对话页也纳入登录门禁，行为与 console 面一致。
    path: '/',
    component: () => import('@/layouts/ConsoleLayout.vue'),
    children: [
      {
        path: '',
        name: 'voice',
        component: () => import('@/views/VoiceView.vue'),
        meta: { face: 'voice', requiresAuth: true, navGroup: 'front', navKey: 'nav.voice', navIcon: 'target', navOrder: 10 }
      },
      {
        // 历史记录独立页：与对话页右侧面板共用 sessionRecords store；
        // 详情页内展开消息面板（对齐原型），不再有 /history/:id 深链。
        path: 'history',
        name: 'history',
        component: () => import('@/views/HistoryView.vue'),
        meta: { face: 'voice', requiresAuth: true, navGroup: 'front', navKey: 'nav.history', navIcon: 'history', navOrder: 20 }
      },
      {
        path: 'tools',
        name: 'tools',
        component: () => import('@/views/ToolsView.vue'),
        meta: { face: 'voice', requiresAuth: true, navGroup: 'front', navKey: 'nav.tools', navIcon: 'wrench', navOrder: 30 }
      },
      {
        path: 'settings',
        name: 'settings',
        component: () => import('@/views/SettingsView.vue'),
        meta: { face: 'voice', requiresAuth: true, navGroup: 'front', navKey: 'nav.settings', navIcon: 'sliders', navOrder: 40 }
      },
      {
        // 无组件记录只是命名空间：`hasRoute` 与 `addRoute` 需要一个挂点。
        // `meta` 会被子路由继承。导航从各子路由的 `navGroup/navKey/navIcon/navOrder` 派生。
        path: 'console',
        name: 'console',
        meta: { face: 'console', requiresAuth: true },
        children: [
          { path: '', redirect: { name: 'overview' } },
          // lb 段
          { path: 'overview', name: 'overview', component: () => import('@/views/OverviewView.vue'),
            meta: { navGroup: 'lb', navKey: 'nav.overview', navIcon: 'layers', navOrder: 10 } },
          { path: 'traffic', name: 'traffic', component: () => import('@/views/TrafficView.vue'),
            meta: { navGroup: 'lb', navKey: 'nav.traffic', navIcon: 'signal', navOrder: 20 } },
          // ops 段
          { path: 'machines', name: 'machines', component: () => import('@/views/InstancesView.vue'),
            meta: { navGroup: 'ops', navKey: 'nav.machines', navIcon: 'server', navOrder: 10 } },
          { path: 'deploy', name: 'deploy', component: () => import('@/views/DeployView.vue'),
            meta: { navGroup: 'ops', navKey: 'nav.deploy', navIcon: 'cpu', navOrder: 20 } },
          { path: 'templates', name: 'templates', component: () => import('@/views/TemplatesView.vue'),
            meta: { navGroup: 'ops', navKey: 'nav.templates', navIcon: 'layers', navOrder: 25 } },
          { path: 'models', name: 'models', component: () => import('@/views/ModelsView.vue'),
            meta: { navGroup: 'ops', navKey: 'nav.models', navIcon: 'cpu', navOrder: 26 } },
          { path: 'services', name: 'services', component: () => import('@/views/ServicesView.vue'),
            meta: { navGroup: 'ops', navKey: 'nav.services', navIcon: 'server', navOrder: 27 } },
          // 管线管理落地页（设计 2026-12-01 §5.2）：侧栏入口，双 Tab（管线/模板）。
          { path: 'pipelines', name: 'pipeline-manage', component: () => import('@/views/PipelineManageView.vue'),
            meta: { navGroup: 'ops', navKey: 'nav.pipelines', navIcon: 'pipeline', navOrder: 22 } },
          // 管线编辑页：不在侧栏（入口在管线管理/机器管理），旧直达链接保留。
          { path: 'pipeline', name: 'pipeline', component: () => import('@/views/PipelineView.vue'),
            meta: { navGroup: 'ops', navIcon: 'pipeline', navOrder: 23, hidden: true } },
          // 旧的 profile 参数树保留为子页（草稿/发布仍可用）。
          { path: 'deploy/profile', name: 'deploy-profile', component: () => import('@/views/ParamsView.vue'),
            meta: { navGroup: 'ops', navIcon: 'sliders', navOrder: 21, hidden: true } },
          // 会话热更已并入设置页；旧路径保留为重定向，查询参数（machine）不丢。
          { path: 'session-update', redirect: (to) => ({ name: 'settings', query: to.query }) },
          { path: 'voices', name: 'voices', component: () => import('@/views/VoicesView.vue'),
            meta: { navGroup: 'ops', navKey: 'nav.voices', navIcon: 'wave', navOrder: 40 } },
          { path: 'audit', name: 'audit', component: () => import('@/views/AuditView.vue'),
            meta: { navGroup: 'ops', navKey: 'nav.audit', navIcon: 'history', navOrder: 60 } },
          { path: 'callbacks', name: 'callbacks', component: () => import('@/views/CallbacksView.vue'),
            meta: { navGroup: 'ops', navKey: 'nav.callbacks', navIcon: 'wrench', navOrder: 70 } },
          // 旧路径 redirect（永久保留；name 只有新名）
          { path: 'params', redirect: { name: 'deploy' } },
          { path: 'instances', redirect: { name: 'machines' } },
          { path: 'instances/trends', redirect: { name: 'traffic' } },
          { path: 'sessions', redirect: (to) => ({ name: 'settings', query: to.query }) }
        ]
      }
    ]
  },
  { path: '/:pathMatch(.*)*', redirect: '/' }
]

const router = createRouter({ history: createWebHistory(), routes })

router.beforeEach((to) => {
  const auth = useAuthStore(pinia)
  // 只看合并后的 `requiresAuth`：对话面与运维面都已上锁，未登录统一拦到登录页。
  if (to.meta.requiresAuth && !auth.signedIn) {
    return { name: 'login', query: { next: to.fullPath } }
  }
  if (to.name === 'login' && auth.signedIn) {
    return { path: '/console' }
  }
  return true
})

export default router
