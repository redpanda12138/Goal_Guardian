<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { api, session, type Admin, type Audit, type Feedback, type Page } from './api'
import KnowledgeView from './KnowledgeView.vue'

type View = 'overview' | 'feedback' | 'admins' | 'audit' | 'knowledge'
type Language = 'zh' | 'en'

const words = {
  zh: {
    title: '管理工作台', subtitle: 'GoalGuardian · 运营与知识管理', signIn: '管理员登录', username: '用户名', password: '密码', login: '登录', logout: '退出登录',
    overview: '概览', feedback: '用户反馈', admins: '管理员', audit: '审计记录', knowledge: '知识库', language: 'English',
    accountCount: '账户总数', newAccounts: '近 7 天新账户', pending: '待处理反馈', processing: '处理中反馈', resolved: '已解决反馈',
    status: '状态', content: '反馈内容', contact: '联系方式', created: '创建时间', actions: '操作', details: '处理', note: '处理备注', save: '保存', cancel: '取消',
    feedbackSearch: '搜索反馈内容或联系方式', search: '搜索',
    all: '全部', PENDING: '待处理', PROCESSING: '处理中', RESOLVED: '已解决', ACTIVE: '启用',
    addAdmin: '新增管理员', create: '创建', disable: '停用', resetPassword: '重置密码', confirmDisable: '确定停用该管理员？', newPassword: '新密码（至少 12 位）',
    actor: '操作人', action: '操作', resource: '对象', outcome: '结果', summary: '变更摘要',
    loading: '加载中…', empty: '暂无记录', previous: '上一页', next: '下一页', total: '共', records: '条',
    loginHint: '使用已创建的管理员账户登录。', loginFailed: '登录失败', sessionExpired: '会话已过期，请重新登录。', retry: '重试',
    knowledgeSoon: '知识库管理将在后续小项接入。', publishedChunks: '已发布内容块', failedJobs: '失败索引任务', draftVersions: '草稿版本', publishedVersions: '已发布版本', retrievalCount: '近 7 天检索次数', noHitRate: '近 7 天无命中率', retrievalP95: '近 7 天检索 P95',
  },
  en: {
    title: 'Admin workspace', subtitle: 'GoalGuardian · Operations and knowledge', signIn: 'Administrator sign in', username: 'Username', password: 'Password', login: 'Sign in', logout: 'Sign out',
    overview: 'Overview', feedback: 'Feedback', admins: 'Administrators', audit: 'Audit log', knowledge: 'Knowledge', language: '中文',
    accountCount: 'Total accounts', newAccounts: 'New accounts in 7 days', pending: 'Pending feedback', processing: 'In progress', resolved: 'Resolved feedback',
    status: 'Status', content: 'Feedback', contact: 'Contact', created: 'Created', actions: 'Actions', details: 'Handle', note: 'Handling note', save: 'Save', cancel: 'Cancel',
    feedbackSearch: 'Search feedback or contact', search: 'Search',
    all: 'All', PENDING: 'Pending', PROCESSING: 'Processing', RESOLVED: 'Resolved', ACTIVE: 'Active',
    addAdmin: 'Add administrator', create: 'Create', disable: 'Disable', resetPassword: 'Reset password', confirmDisable: 'Disable this administrator?', newPassword: 'New password (at least 12 characters)',
    actor: 'Actor', action: 'Action', resource: 'Resource', outcome: 'Outcome', summary: 'Change summary',
    loading: 'Loading…', empty: 'No records', previous: 'Previous', next: 'Next', total: 'Total', records: 'records',
    loginHint: 'Sign in with an existing administrator account.', loginFailed: 'Sign in failed', sessionExpired: 'Session expired. Sign in again.', retry: 'Retry',
    knowledgeSoon: 'Knowledge management will be connected in a later increment.', publishedChunks: 'Published chunks', failedJobs: 'Failed indexing jobs', draftVersions: 'Draft versions', publishedVersions: 'Published versions', retrievalCount: 'Retrievals in 7 days', noHitRate: 'No-hit rate in 7 days', retrievalP95: 'Retrieval P95 in 7 days',
  },
} as const

const language = ref<Language>(localStorage.getItem('goalguardian_admin_language') === 'en' ? 'en' : 'zh')
const t = computed(() => words[language.value])
watch(language, value => { localStorage.setItem('goalguardian_admin_language', value); document.documentElement.lang = value === 'zh' ? 'zh-CN' : 'en' })
const view = ref<View>('overview')
const loggedIn = ref(false)
const currentAdmin = ref<{ id: string; username: string } | null>(null)
const username = ref('')
const password = ref('')
const error = ref('')
const notice = ref('')
const busy = ref(false)
const loading = ref(false)
const overview = ref<{ account_count: number; new_accounts_7d: number; feedback_by_status: Record<string, number>; knowledge_versions_by_status: Record<string, number>; published_chunk_count: number; failed_index_job_count: number; retrieval_count_7d: number; no_hit_rate_7d: number; retrieval_p95_ms_7d: number | null } | null>(null)
const feedback = ref<Page<Feedback>>({ total: 0, items: [] })
const admins = ref<Page<Admin>>({ total: 0, items: [] })
const audit = ref<Page<Audit>>({ total: 0, items: [] })
const page = ref(1)
const feedbackFilter = ref('')
const feedbackSearchInput = ref('')
const feedbackQuery = ref('')
const selectedFeedback = ref<Feedback | null>(null)
const editStatus = ref('PENDING')
const editNote = ref('')
const showCreate = ref(false)
const newUsername = ref('')
const newPassword = ref('')
const resetting = ref<Admin | null>(null)
let latestLoad = 0

function date(value: string | null | undefined) { return value ? new Date(value).toLocaleString(language.value === 'zh' ? 'zh-CN' : 'en-US') : '—' }
function status(value: string) { return (t.value as Record<string, string>)[value] || value }
function fail(e: unknown) {
  const message = e instanceof Error ? e.message : String(e)
  if (!session.token && loggedIn.value) { loggedIn.value = false; currentAdmin.value = null; error.value = t.value.sessionExpired }
  else error.value = message
}
async function load() {
  if (!loggedIn.value) return
  const requestId = ++latestLoad
  const requestedView = view.value
  loading.value = true; error.value = ''
  try {
    if (requestedView === 'overview') {
      const result = await api<typeof overview.value>('/overview')
      if (requestId === latestLoad) overview.value = result
    }
    if (requestedView === 'feedback') {
      const params = new URLSearchParams({ page: String(page.value), page_size: '20' })
      if (feedbackFilter.value) params.set('status', feedbackFilter.value)
      if (feedbackQuery.value) params.set('q', feedbackQuery.value)
      const result = await api<Page<Feedback>>(`/feedback?${params}`)
      if (requestId === latestLoad) feedback.value = result
    }
    if (requestedView === 'admins') {
      const result = await api<Page<Admin>>(`/admins?page=${page.value}&page_size=20`)
      if (requestId === latestLoad) admins.value = result
    }
    if (requestedView === 'audit') {
      const result = await api<Page<Audit>>(`/audit?page=${page.value}&page_size=20`)
      if (requestId === latestLoad) audit.value = result
    }
  } catch (e) { if (requestId === latestLoad) fail(e) }
  finally { if (requestId === latestLoad) loading.value = false }
}
watch(view, () => { page.value = 1; selectedFeedback.value = null; void load() })
watch([page, feedbackFilter, feedbackQuery], () => { if (view.value === 'feedback' || view.value === 'admins' || view.value === 'audit') void load() })
function switchView(next: View) { if (view.value === next) void load(); else view.value = next }
function changeFilter(value: string) { page.value = 1; feedbackFilter.value = value }
function applyFeedbackSearch() {
  const next = feedbackSearchInput.value.trim()
  if (page.value === 1 && feedbackQuery.value === next) { void load(); return }
  page.value = 1; feedbackQuery.value = next
}

async function login() {
  busy.value = true; error.value = ''
  try {
    const result = await api<{ token: string; admin: Admin }>('/login', { method: 'POST', body: JSON.stringify({ username: username.value, password: password.value }) })
    session.token = result.token; currentAdmin.value = result.admin; loggedIn.value = true; password.value = ''; await load()
  } catch (e) { fail(e) } finally { busy.value = false }
}
function logout() { latestLoad++; session.clear(); loggedIn.value = false; currentAdmin.value = null; password.value = ''; error.value = ''; loading.value = false }
function edit(item: Feedback) { selectedFeedback.value = item; editStatus.value = item.status; editNote.value = item.admin_note || ''; error.value = '' }
async function saveFeedback() {
  if (!selectedFeedback.value) return
  busy.value = true; error.value = ''
  try {
    await api(`/feedback/${selectedFeedback.value.id}`, { method: 'PATCH', body: JSON.stringify({ status: editStatus.value, admin_note: editNote.value }) })
    selectedFeedback.value = null; await load()
  } catch (e) { fail(e) } finally { busy.value = false }
}
async function createAdmin() {
  busy.value = true; error.value = ''
  try {
    await api('/admins', { method: 'POST', body: JSON.stringify({ username: newUsername.value, password: newPassword.value }) })
    showCreate.value = false; newUsername.value = ''; newPassword.value = ''; await load()
  } catch (e) { fail(e) } finally { busy.value = false }
}
async function disableAdmin(item: Admin) {
  if (!window.confirm(t.value.confirmDisable)) return
  busy.value = true; error.value = ''
  try { await api(`/admins/${item.id}/status`, { method: 'PATCH' }); await load() }
  catch (e) { fail(e) } finally { busy.value = false }
}
async function resetPassword() {
  if (!resetting.value) return
  busy.value = true; error.value = ''
  try {
    await api(`/admins/${resetting.value.id}/reset-password`, { method: 'POST', body: JSON.stringify({ password: newPassword.value }) })
    resetting.value = null; newPassword.value = ''; notice.value = t.value.resetPassword
  } catch (e) { fail(e) } finally { busy.value = false }
}
const currentTotal = computed(() => view.value === 'feedback' ? feedback.value.total : view.value === 'admins' ? admins.value.total : audit.value.total)
onMounted(async () => {
  document.documentElement.lang = language.value === 'zh' ? 'zh-CN' : 'en'
  if (!session.token) return
  try { currentAdmin.value = await api('/me'); loggedIn.value = true; await load() }
  catch { session.clear() }
})
</script>

<template>
  <div class="app-shell">
    <header class="topbar">
      <div class="brand"><span class="brand-mark">G</span><div><strong>GoalGuardian</strong><small>{{ t.subtitle }}</small></div></div>
      <div class="top-actions"><button class="text-button" @click="language = language === 'zh' ? 'en' : 'zh'">{{ t.language }}</button><span v-if="loggedIn" class="account-pill">{{ currentAdmin?.username }}</span><button v-if="loggedIn" class="text-button" @click="logout">{{ t.logout }}</button></div>
    </header>
    <main v-if="!loggedIn" class="login-wrap"><section class="login-card"><div class="eyebrow">GOALGUARDIAN ADMIN</div><h1>{{ t.signIn }}</h1><p>{{ t.loginHint }}</p><form @submit.prevent="login"><label>{{ t.username }}<input v-model.trim="username" autocomplete="username" required maxlength="80" /></label><label>{{ t.password }}<input v-model="password" type="password" autocomplete="current-password" required /></label><p v-if="error" class="error" role="alert">{{ error }}</p><button class="primary full" :disabled="busy">{{ busy ? t.loading : t.login }}</button></form></section></main>
    <div v-else class="workspace">
      <nav class="sidebar" :aria-label="t.title"><div class="nav-heading">WORKSPACE</div><button v-for="item in (['overview','feedback','knowledge','admins','audit'] as View[])" :key="item" :class="{ active: view === item }" @click="switchView(item)">{{ t[item] }}</button><div class="sidebar-foot">GoalGuardian<br>Administration</div></nav>
      <main class="content"><div class="page-heading"><div><div class="eyebrow">GOALGUARDIAN / {{ view.toUpperCase() }}</div><h1>{{ t[view] }}</h1></div><button class="secondary" @click="load">{{ t.retry }}</button></div>
        <p v-if="error" class="error banner" role="alert">{{ error }}</p><p v-if="notice" class="notice" role="status">{{ notice }}</p>
        <div v-if="loading" class="loading">{{ t.loading }}</div>
        <template v-else-if="view === 'overview'"><div class="metrics"><article class="metric"><span>{{ t.accountCount }}</span><strong>{{ overview?.account_count ?? '—' }}</strong></article><article class="metric"><span>{{ t.newAccounts }}</span><strong>{{ overview?.new_accounts_7d ?? '—' }}</strong></article><article class="metric"><span>{{ t.pending }}</span><strong>{{ overview?.feedback_by_status.PENDING ?? 0 }}</strong></article><article class="metric"><span>{{ t.processing }}</span><strong>{{ overview?.feedback_by_status.PROCESSING ?? 0 }}</strong></article><article class="metric"><span>{{ t.resolved }}</span><strong>{{ overview?.feedback_by_status.RESOLVED ?? 0 }}</strong></article><article class="metric"><span>{{ t.draftVersions }}</span><strong>{{ overview?.knowledge_versions_by_status.DRAFT ?? 0 }}</strong></article><article class="metric"><span>{{ t.publishedVersions }}</span><strong>{{ overview?.knowledge_versions_by_status.PUBLISHED ?? 0 }}</strong></article><article class="metric"><span>{{ t.publishedChunks }}</span><strong>{{ overview?.published_chunk_count ?? 0 }}</strong></article><article class="metric"><span>{{ t.failedJobs }}</span><strong>{{ overview?.failed_index_job_count ?? 0 }}</strong></article><article class="metric"><span>{{ t.retrievalCount }}</span><strong>{{ overview?.retrieval_count_7d ?? 0 }}</strong></article><article class="metric"><span>{{ t.noHitRate }}</span><strong>{{ ((overview?.no_hit_rate_7d ?? 0) * 100).toFixed(1) }}%</strong></article><article class="metric"><span>{{ t.retrievalP95 }}</span><strong>{{ overview?.retrieval_p95_ms_7d == null ? '—' : `${overview.retrieval_p95_ms_7d} ms` }}</strong></article></div></template>
        <template v-else-if="view === 'feedback'"><div class="toolbar feedback-toolbar"><select :value="feedbackFilter" @change="changeFilter(($event.target as HTMLSelectElement).value)"><option value="">{{ t.all }}</option><option v-for="option in ['PENDING','PROCESSING','RESOLVED']" :key="option" :value="option">{{ status(option) }}</option></select><form class="feedback-search" @submit.prevent="applyFeedbackSearch"><input v-model="feedbackSearchInput" type="search" maxlength="100" :placeholder="t.feedbackSearch" :aria-label="t.feedbackSearch" /><button class="secondary">{{ t.search }}</button></form></div><div class="table-wrap"><table><thead><tr><th>ID</th><th>{{ t.content }}</th><th>{{ t.contact }}</th><th>{{ t.status }}</th><th>{{ t.created }}</th><th>{{ t.actions }}</th></tr></thead><tbody><tr v-for="item in feedback.items" :key="item.id"><td>#{{ item.id }}</td><td class="wide-cell">{{ item.content }}</td><td>{{ item.contact }}</td><td><span class="badge">{{ status(item.status) }}</span></td><td>{{ date(item.create_time) }}</td><td><button class="link-button" @click="edit(item)">{{ t.details }}</button></td></tr><tr v-if="!feedback.items.length"><td colspan="6" class="empty">{{ t.empty }}</td></tr></tbody></table></div></template>
        <template v-else-if="view === 'admins'"><div class="toolbar"><button class="primary" @click="showCreate = true; newPassword = ''">+ {{ t.addAdmin }}</button></div><div class="table-wrap"><table><thead><tr><th>{{ t.username }}</th><th>{{ t.status }}</th><th>{{ t.created }}</th><th>{{ t.actions }}</th></tr></thead><tbody><tr v-for="item in admins.items" :key="item.id"><td>{{ item.username }}</td><td><span class="badge">{{ item.disabled_at ? t.disable : status(item.status) }}</span></td><td>{{ date(item.created_at) }}</td><td class="actions"><button class="link-button" @click="resetting = item; newPassword = ''">{{ t.resetPassword }}</button><button v-if="!item.disabled_at && item.id !== currentAdmin?.id" class="link-button danger" @click="disableAdmin(item)">{{ t.disable }}</button></td></tr><tr v-if="!admins.items.length"><td colspan="4" class="empty">{{ t.empty }}</td></tr></tbody></table></div></template>
        <template v-else-if="view === 'audit'"><div class="table-wrap"><table><thead><tr><th>{{ t.created }}</th><th>{{ t.actor }}</th><th>{{ t.action }}</th><th>{{ t.resource }}</th><th>{{ t.outcome }}</th><th>{{ t.summary }}</th></tr></thead><tbody><tr v-for="item in audit.items" :key="item.id"><td>{{ date(item.create_time) }}</td><td>{{ item.actor_id }}</td><td>{{ item.action }}</td><td>{{ item.resource_type }} · {{ item.resource_id }}</td><td>{{ item.outcome }}</td><td>{{ item.change_summary || '—' }}</td></tr><tr v-if="!audit.items.length"><td colspan="6" class="empty">{{ t.empty }}</td></tr></tbody></table></div></template>
        <KnowledgeView v-else :language="language" :admin-id="currentAdmin?.id || ''" />
        <div v-if="view !== 'overview' && view !== 'knowledge'" class="pagination"><span>{{ t.total }} {{ currentTotal }} {{ t.records }}</span><div><button class="secondary" :disabled="page <= 1" @click="page--">{{ t.previous }}</button><span>{{ page }}</span><button class="secondary" :disabled="page * 20 >= currentTotal" @click="page++">{{ t.next }}</button></div></div>
      </main>
    </div>
    <div v-if="selectedFeedback" class="modal-backdrop" @click.self="selectedFeedback = null"><section class="modal" role="dialog" aria-modal="true" :aria-label="t.details"><h2>{{ t.details }} #{{ selectedFeedback.id }}</h2><p class="original">{{ selectedFeedback.content }}</p><p>{{ t.contact }}: {{ selectedFeedback.contact }}</p><label>{{ t.status }}<select v-model="editStatus"><option v-for="option in ['PENDING','PROCESSING','RESOLVED']" :key="option" :value="option">{{ status(option) }}</option></select></label><label>{{ t.note }}<textarea v-model="editNote" maxlength="2000" rows="5"></textarea></label><div class="modal-actions"><button class="secondary" @click="selectedFeedback = null">{{ t.cancel }}</button><button class="primary" :disabled="busy" @click="saveFeedback">{{ t.save }}</button></div></section></div>
    <div v-if="showCreate || resetting" class="modal-backdrop" @click.self="showCreate = false; resetting = null"><section class="modal" role="dialog" aria-modal="true" :aria-label="resetting ? t.resetPassword : t.addAdmin"><h2>{{ resetting ? t.resetPassword : t.addAdmin }}</h2><form @submit.prevent="resetting ? resetPassword() : createAdmin()"><label v-if="!resetting">{{ t.username }}<input v-model.trim="newUsername" required maxlength="80" autocomplete="off" /></label><label>{{ resetting ? t.newPassword : t.password }}<input v-model="newPassword" type="password" required minlength="12" autocomplete="new-password" /></label><div class="modal-actions"><button type="button" class="secondary" @click="showCreate = false; resetting = null">{{ t.cancel }}</button><button class="primary" :disabled="busy">{{ resetting ? t.save : t.create }}</button></div></form></section></div>
  </div>
</template>
