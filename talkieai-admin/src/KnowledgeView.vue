<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api, type Page } from './api'

type Document = { id: string; title: string; language: string; publisher: string; source_url: string | null; created_at: string; current_version_id: string | null; archived_at: string | null }
type Version = { id: string; document_id: string; version_number: number; status: string; created_by: string; reviewed_by: string | null; review_note: string | null; markdown_content: string }
type Chunk = { id: string; position: number; heading_path: string; content: string; excluded: boolean }
type Job = { id: string; version_id: string; status: string; attempts: number; error_code: string | null }
type Retrieval = { source_id: string; content: string; score: number; metadata: { title?: string; publisher?: string; retrieval_mode?: string } }
type Settings = { lexical_candidates: number; vector_candidates: number; lexical_weight: number; vector_weight: number; minimum_similarity: number; rrf_constant: number }
const props = defineProps<{ language: 'zh' | 'en'; adminId: string }>()
const maxMarkdownBytes = 2_000_000
const words = {
  zh: { add: '导入 Markdown', title: '标题', publisher: '来源或发布机构', language: '语言', source: '来源 URL（选填）', markdown: 'Markdown 原文', upload: '导入', cancel: '取消', document: '资料', version: '版本', draft: '草稿', approved: '已审核', author: '录入人', reviewer: '审核人', chunks: '内容分块', exclude: '排除', include: '纳入', edit: '编辑', save: '保存', approve: '审核通过', note: '审核说明（选填）', newVersion: '新建版本', empty: '暂无资料', back: '返回列表', noContent: '请填写 Markdown 内容或选择 .md 文件。', file: '选择 .md 文件', pending: '待审核', approveHint: '审核须由另一名管理员完成。', unpublished: '只有审核、索引并发布后的内容会进入正式检索。', loading: '加载中…', index: '开始索引', retryIndex: '重试索引', refreshJob: '刷新任务', publish: '发布此版本', job: '索引任务', current: '当前发布版本', retrieval: '检索测试', query: '输入要测试的问题', search: '测试检索', noResults: '没有匹配的已发布内容', archived: '已归档资料', active: '当前资料', archive: '归档资料', archiveConfirm: '归档后此资料将立即退出正式检索。确定归档？', archivedState: '已归档', jobHistory: '索引任务记录', hideJobs: '收起任务记录', jobError: '错误', refresh: '刷新', settings: '检索参数', lexicalCandidates: '词法候选数', vectorCandidates: '向量候选数', lexicalWeight: '词法权重', vectorWeight: '向量权重', minimumSimilarity: '最低相似度', rrfConstant: 'RRF 常量', reset: '恢复默认值', resetConfirm: '恢复默认检索参数会立即影响后续检索。确定继续？', previous: '上一页', next: '下一页', total: '共', records: '条' },
  en: { add: 'Import Markdown', title: 'Title', publisher: 'Source or publisher', language: 'Language', source: 'Source URL (optional)', markdown: 'Markdown source', upload: 'Import', cancel: 'Cancel', document: 'Document', version: 'Version', draft: 'Draft', approved: 'Approved', author: 'Author', reviewer: 'Reviewer', chunks: 'Content chunks', exclude: 'Exclude', include: 'Include', edit: 'Edit', save: 'Save', approve: 'Approve', note: 'Review note (optional)', newVersion: 'New version', empty: 'No documents', back: 'Back to list', noContent: 'Enter Markdown content or choose an .md file.', file: 'Choose .md file', pending: 'Awaiting review', approveHint: 'A different administrator must approve this version.', unpublished: 'Only reviewed, indexed, and published content enters live retrieval.', loading: 'Loading…', index: 'Start indexing', retryIndex: 'Retry indexing', refreshJob: 'Refresh job', publish: 'Publish version', job: 'Indexing job', current: 'Current published version', retrieval: 'Retrieval test', query: 'Enter a question to test', search: 'Test retrieval', noResults: 'No matching published content', archived: 'Archived documents', active: 'Current documents', archive: 'Archive document', archiveConfirm: 'Archiving immediately removes this document from live retrieval. Continue?', archivedState: 'Archived', jobHistory: 'Indexing job history', hideJobs: 'Hide job history', jobError: 'Error', refresh: 'Refresh', settings: 'Retrieval settings', lexicalCandidates: 'Lexical candidates', vectorCandidates: 'Vector candidates', lexicalWeight: 'Lexical weight', vectorWeight: 'Vector weight', minimumSimilarity: 'Minimum similarity', rrfConstant: 'RRF constant', reset: 'Restore defaults', resetConfirm: 'Restoring defaults immediately changes future retrieval. Continue?', previous: 'Previous', next: 'Next', total: 'Total', records: 'records' },
} as const
const t = computed(() => words[props.language])
const jobStatusFilterLabel = computed(() => props.language === 'zh' ? '任务状态' : 'Job status')
const allJobStatusesLabel = computed(() => props.language === 'zh' ? '全部状态' : 'All statuses')
const stateWords = {
  zh: { DRAFT: '草稿', APPROVED: '已审核', QUEUED: '排队中', RUNNING: '索引中',
    INDEXING: '索引中', INDEXING_FAILED: '索引失败', FAILED: '失败',
    SUCCEEDED: '索引完成', STAGED: '待发布', PUBLISHED: '已发布', SUPERSEDED: '旧版本' },
  en: { DRAFT: 'Draft', APPROVED: 'Approved', QUEUED: 'Queued', RUNNING: 'Indexing',
    INDEXING: 'Indexing', INDEXING_FAILED: 'Index failed', FAILED: 'Failed',
    SUCCEEDED: 'Indexed', STAGED: 'Ready to publish', PUBLISHED: 'Published', SUPERSEDED: 'Superseded' },
} as const
function statusLabel(value: string) { return (stateWords[props.language] as Record<string, string>)[value] || value }
function safeSourceUrl(value: string | null) {
  if (!value || value !== value.trim() || /[\u0000-\u001f]/.test(value)) return ''
  try {
    const url = new URL(value)
    return (url.protocol === 'https:' || url.protocol === 'http:') && !url.username && !url.password ? url.href : ''
  } catch { return '' }
}
const documents = ref<Page<Document>>({ total: 0, items: [] })
const documentPage = ref(1)
const documentPageSize = 20
const showArchived = ref(false)
const selected = ref<Document | null>(null)
const versions = ref<Version[]>([])
const activeVersion = ref<Version | null>(null)
const chunks = ref<Chunk[]>([])
const showForm = ref(false)
const versionMode = ref(false)
const title = ref('')
const publisher = ref('')
const docLanguage = ref('en')
const sourceUrl = ref('')
const markdown = ref('')
const uploadFile = ref<File | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const reviewNote = ref('')
const editing = ref<Chunk | null>(null)
const editedContent = ref('')
const error = ref('')
const busy = ref(false)
const loading = ref(false)
const job = ref<Job | null>(null)
const showJobs = ref(false)
const jobHistory = ref<Page<Job>>({ total: 0, items: [] })
const jobPage = ref(1)
const jobStatus = ref('')
const query = ref('')
const retrieval = ref<Retrieval[] | null>(null)
const previewQuery = ref('')
const previewItems = ref<Retrieval[] | null>(null)
const previewBusy = ref(false)
let previewRequest = 0
const settings = ref<Settings | null>(null)
const showSettings = ref(false)
type Rebuild = { status: string; chunk_count: number; error_code: string | null }
const rebuild = ref<Rebuild | null>(null)
const rebuilding = ref(false)
const rebuildError = ref('')
async function checkRebuild(start = false) {
  if (rebuilding.value) return
  if (start && !window.confirm(props.language === 'zh'
    ? '将所有当前发布的分块发送至智谱重新生成向量，可能产生费用。继续？'
    : 'Send all current published chunks to Zhipu for fresh embeddings? Charges may apply.')) return
  rebuilding.value = true
  rebuildError.value = ''
  try {
    if (start) await api('/rag/rebuild', { method: 'POST' })
    rebuild.value = await api<Rebuild | null>('/rag/rebuild')
  } catch (e) {
    rebuildError.value = e instanceof Error ? e.message : String(e)
  } finally { rebuilding.value = false }
}
onMounted(() => checkRebuild())
let latestDocumentLoad = 0
let latestDetailLoad = 0
let latestVersionLoad = 0

function message(e: unknown) { error.value = e instanceof Error ? e.message : String(e) }
async function loadDocuments() {
  const requestId = ++latestDocumentLoad
  const requestedPage = documentPage.value
  const requestedArchived = showArchived.value
  loading.value = true; error.value = ''
  try {
    const result = await api<Page<Document>>(`/rag/documents?page=${requestedPage}&page_size=${documentPageSize}&archived=${requestedArchived}`)
    if (requestId !== latestDocumentLoad) return
    if (!result.items.length && requestedPage > 1 && result.total <= (requestedPage - 1) * documentPageSize) {
      documentPage.value = Math.max(1, Math.ceil(result.total / documentPageSize))
      await loadDocuments()
    } else documents.value = result
  }
  catch (e) { if (requestId === latestDocumentLoad) message(e) }
  finally { if (requestId === latestDocumentLoad) loading.value = false }
}
function toggleArchived() { showArchived.value = !showArchived.value; documentPage.value = 1; void loadDocuments() }
function changeDocumentPage(delta: number) { documentPage.value += delta; void loadDocuments() }
function resetReview() {
  ++previewRequest
  previewQuery.value = ''
  previewItems.value = null
  previewBusy.value = false
  editing.value = null
  editedContent.value = ''
  reviewNote.value = ''
  activeVersion.value = null
  chunks.value = []
  job.value = null
}
async function openDocument(item: Document) {
  const requestId = ++latestDetailLoad
  ++latestVersionLoad
  loading.value = true; error.value = ''; selected.value = item
  versions.value = []; resetReview()
  try {
    const result = await api<{ document: Document; versions: Version[] }>(`/rag/documents/${item.id}`)
    if (requestId !== latestDetailLoad) return
    selected.value = result.document; versions.value = result.versions
    if (versions.value.length) await openVersion(versions.value[0])
  } catch (e) { if (requestId === latestDetailLoad) message(e) }
  finally { if (requestId === latestDetailLoad) loading.value = false }
}
async function openVersion(version: Version) {
  const requestId = ++latestVersionLoad
  loading.value = true; error.value = ''
  if (activeVersion.value?.id !== version.id) resetReview()
  try {
    const result = await api<{ version: Version; items: Chunk[] }>(`/rag/versions/${version.id}/chunks`)
    if (requestId !== latestVersionLoad || selected.value?.id !== version.document_id) return
    activeVersion.value = result.version; chunks.value = result.items
  } catch (e) { if (requestId === latestVersionLoad) message(e) }
  finally { if (requestId === latestVersionLoad) loading.value = false }
}
function backToDocuments() {
  ++latestDetailLoad; ++latestVersionLoad
  selected.value = null; versions.value = []; resetReview()
  loading.value = false
}
function openCreate(isVersion: boolean) { versionMode.value = isVersion; markdown.value = ''; uploadFile.value = null; error.value = ''; showForm.value = true }
function editMarkdown() { uploadFile.value = null; if (fileInput.value) fileInput.value.value = '' }
async function readFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  markdown.value = ''
  uploadFile.value = null
  if (!file.name.toLowerCase().endsWith('.md') || file.size > maxMarkdownBytes) { error.value = props.language === 'zh' ? '只支持不超过 2 MB 的 .md 文件' : 'Only .md files up to 2 MB are supported'; input.value = ''; return }
  try {
    markdown.value = new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer())
    uploadFile.value = file
    error.value = ''
  } catch {
    error.value = props.language === 'zh' ? '文件必须使用有效的 UTF-8 编码' : 'The file must contain valid UTF-8 text'
    input.value = ''
  }
}
async function submit() {
  if (!markdown.value.trim()) { error.value = t.value.noContent; return }
  if (new TextEncoder().encode(markdown.value).length > maxMarkdownBytes) { error.value = props.language === 'zh' ? 'Markdown 内容不能超过 2 MB' : 'Markdown content must not exceed 2 MB'; return }
  busy.value = true; error.value = ''
  try {
    if (versionMode.value && selected.value) {
      if (uploadFile.value) {
        const data = new FormData()
        data.append('file', uploadFile.value)
        await api(`/rag/uploads/documents/${selected.value.id}/versions`, { method: 'POST', body: data })
      } else {
        await api(`/rag/documents/${selected.value.id}/versions`, { method: 'POST', body: JSON.stringify({ markdown_content: markdown.value }) })
      }
      showForm.value = false; await openDocument(selected.value)
    } else {
      let result: { document: Document }
      if (uploadFile.value) {
        const data = new FormData()
        data.append('title', title.value)
        data.append('publisher', publisher.value)
        data.append('language', docLanguage.value)
        if (sourceUrl.value) data.append('source_url', sourceUrl.value)
        data.append('file', uploadFile.value)
        result = await api<{ document: Document }>('/rag/uploads/documents', { method: 'POST', body: data })
      } else {
        result = await api<{ document: Document }>('/rag/documents', { method: 'POST', body: JSON.stringify({ title: title.value, publisher: publisher.value, language: docLanguage.value, source_url: sourceUrl.value || null, markdown_content: markdown.value }) })
      }
      showForm.value = false; documentPage.value = 1; await loadDocuments(); await openDocument(result.document)
    }
  } catch (e) { message(e) } finally { busy.value = false }
}
async function updateChunk(chunk: Chunk, content: string, excluded: boolean) {
  busy.value = true; error.value = ''
  try {
    await api(`/rag/chunks/${chunk.id}`, { method: 'PATCH', body: JSON.stringify({ content, excluded }) })
    editing.value = null
    if (activeVersion.value) await openVersion(activeVersion.value)
  } catch (e) { message(e) } finally { busy.value = false }
}
async function approve() {
  if (!activeVersion.value) return
  busy.value = true; error.value = ''
  try {
    await api(`/rag/versions/${activeVersion.value.id}/approve`, { method: 'POST', body: JSON.stringify({ note: reviewNote.value || null }) })
    if (selected.value) await openDocument(selected.value)
  } catch (e) { message(e) } finally { busy.value = false }
}
async function startIndex() {
  if (!activeVersion.value) return
  busy.value = true; error.value = ''
  try { job.value = await api<Job>(`/rag/versions/${activeVersion.value.id}/index`, { method: 'POST' }) }
  catch (e) { message(e) } finally { busy.value = false }
}
async function refreshJob() {
  if (!job.value) return
  busy.value = true; error.value = ''
  try {
    const updated = await api<Job>(`/rag/jobs/${job.value.id}`)
    if (selected.value && (updated.status === 'SUCCEEDED' || updated.status === 'FAILED')) await openDocument(selected.value)
    job.value = updated
  } catch (e) { message(e) } finally { busy.value = false }
}
async function loadJobHistory() {
  busy.value = true; error.value = ''
  try { jobHistory.value = await api(`/rag/jobs?page=${jobPage.value}&page_size=20${jobStatus.value ? `&status=${jobStatus.value}` : ''}`) }
  catch (e) { message(e) } finally { busy.value = false }
}
async function toggleJobHistory() {
  showJobs.value = !showJobs.value
  if (showJobs.value) await loadJobHistory()
}
async function toggleSettings() {
  showSettings.value = !showSettings.value
  if (showSettings.value) {
    try { settings.value = await api<Settings>('/rag/settings') }
    catch (e) { message(e) }
  }
}
async function saveSettings() {
  if (!settings.value) return
  busy.value = true; error.value = ''
  try { settings.value = await api<Settings>('/rag/settings', { method: 'PATCH', body: JSON.stringify(settings.value) }) }
  catch (e) { message(e) } finally { busy.value = false }
}
async function resetSettings() {
  if (!window.confirm(t.value.resetConfirm)) return
  busy.value = true; error.value = ''
  try { settings.value = await api<Settings>('/rag/settings/reset', { method: 'POST' }) }
  catch (e) { message(e) } finally { busy.value = false }
}
async function publish() {
  if (!activeVersion.value || !selected.value) return
  busy.value = true; error.value = ''
  try {
    await api(`/rag/versions/${activeVersion.value.id}/publish`, { method: 'POST' })
    await openDocument(selected.value)
  } catch (e) { message(e) } finally { busy.value = false }
}
async function archiveDocument() {
  if (!selected.value || !window.confirm(t.value.archiveConfirm)) return
  busy.value = true; error.value = ''
  try {
    await api(`/rag/documents/${selected.value.id}/archive`, { method: 'POST' })
    backToDocuments()
    await loadDocuments()
  } catch (e) { message(e) } finally { busy.value = false }
}
async function previewStaged() {
  const version = activeVersion.value
  const question = previewQuery.value.trim()
  if (version?.status !== 'STAGED' || !question || previewBusy.value) return
  const request = ++previewRequest
  previewBusy.value = true
  previewItems.value = null
  error.value = ''
  try {
    const result = await api<{ items: Retrieval[] }>(`/rag/versions/${version.id}/preview`, {
      method: 'POST', body: JSON.stringify({ query: question }),
    })
    if (request === previewRequest) previewItems.value = result.items
  } catch (e) { if (request === previewRequest) message(e) }
  finally { if (request === previewRequest) previewBusy.value = false }
}
async function testRetrieval() {
  if (!query.value.trim()) return
  busy.value = true; error.value = ''
  try {
    const result = await api<{ items: Retrieval[] }>('/rag/retrieve-test', {
      method: 'POST', body: JSON.stringify({ query: query.value.trim() }),
    })
    retrieval.value = result.items
  } catch (e) { message(e) } finally { busy.value = false }
}
onMounted(loadDocuments)
</script>

<template>
  <div class="knowledge">
    <p class="knowledge-hint">{{ t.unpublished }}</p>
    <section class="approval-box retrieval-test">
      <strong>{{ language === 'zh' ? '已发布知识库 · 全量向量重建' : 'Published knowledge · Full vector rebuild' }}</strong>
      <span>Zhipu · embedding-3 · 1024</span>
      <p v-if="rebuildError" role="alert">{{ rebuildError }}</p>
      <span v-else-if="rebuild" role="status">
        {{ rebuild.status === 'QUEUED' ? (language === 'zh' ? '排队或处理中' : 'Queued or processing') : statusLabel(rebuild.status) }}
        <template v-if="rebuild.status === 'SUCCEEDED'"> · {{ t.chunks }} {{ rebuild.chunk_count }}</template>
        <template v-if="rebuild.error_code"> · {{ rebuild.error_code }}</template>
      </span>
      <div class="chunk-actions">
        <button class="secondary" :disabled="rebuilding" @click="checkRebuild()">{{ t.refresh }}</button>
        <button class="secondary" :disabled="rebuilding || !!rebuildError || rebuild?.status === 'QUEUED'" @click="checkRebuild(true)">
          {{ language === 'zh' ? '重建全部向量' : 'Rebuild all vectors' }}
        </button>
      </div>
    </section>
    <p v-if="error" class="error banner" role="alert">{{ error }}</p>
    <p v-if="loading">{{ t.loading }}</p>
    <template v-if="!selected">
      <div class="toolbar"><button class="primary" @click="openCreate(false)">+ {{ t.add }}</button><button class="secondary" :disabled="loading" @click="toggleArchived">{{ showArchived ? t.active : t.archived }}</button></div>
      <div class="table-wrap"><table><thead><tr><th>{{ t.title }}</th><th>{{ t.language }}</th><th>{{ t.publisher }}</th><th>{{ t.source }}</th></tr></thead><tbody><tr v-for="item in documents.items" :key="item.id" class="clickable" @click="openDocument(item)"><td><button class="link-button">{{ item.title }}</button></td><td>{{ item.language }}</td><td>{{ item.publisher }}</td><td>{{ item.source_url || '—' }}</td></tr><tr v-if="!documents.items.length"><td colspan="4" class="empty">{{ t.empty }}</td></tr></tbody></table></div>
      <div class="pagination"><span>{{ t.total }} {{ documents.total }} {{ t.records }}</span><div><button class="secondary" :disabled="loading || documentPage <= 1" @click="changeDocumentPage(-1)">{{ t.previous }}</button><span>{{ documentPage }}</span><button class="secondary" :disabled="loading || documentPage * documentPageSize >= documents.total" @click="changeDocumentPage(1)">{{ t.next }}</button></div></div>
    </template>
    <template v-else><div class="knowledge-head"><button class="secondary" @click="backToDocuments">← {{ t.back }}</button><span v-if="selected.archived_at">{{ t.archivedState }}</span><button v-else class="secondary" :disabled="busy" @click="archiveDocument">{{ t.archive }}</button><button v-if="!selected.archived_at" class="primary" @click="openCreate(true)">+ {{ t.newVersion }}</button></div><h2>{{ selected.title }}</h2><p>{{ selected.publisher }} · {{ selected.language }} <a v-if="safeSourceUrl(selected.source_url)" :href="safeSourceUrl(selected.source_url)" target="_blank" rel="noopener noreferrer">{{ t.source }}</a></p><div class="version-tabs"><button v-for="item in versions" :key="item.id" :class="{ active: activeVersion?.id === item.id }" @click="openVersion(item)">v{{ item.version_number }} · {{ statusLabel(item.status) }}</button></div><template v-if="activeVersion"><div class="review-strip"><span>{{ t.author }}: {{ activeVersion.created_by }} · {{ t.reviewer }}: {{ activeVersion.reviewed_by || '—' }}</span><span v-if="activeVersion.status === 'DRAFT' && activeVersion.created_by === adminId">{{ t.approveHint }}</span></div><div class="knowledge-section"><h3>{{ t.chunks }} ({{ chunks.length }})</h3><article v-for="chunk in chunks" :key="chunk.id" class="chunk-card" :class="{ excluded: chunk.excluded }"><div class="chunk-meta"><strong>#{{ chunk.position + 1 }} · {{ chunk.heading_path || '—' }}</strong><span>{{ chunk.excluded ? t.exclude : t.include }}</span></div><template v-if="editing?.id === chunk.id"><textarea v-model="editedContent" maxlength="1000" rows="6"></textarea><div class="chunk-actions"><button class="secondary" @click="editing = null">{{ t.cancel }}</button><button class="primary" :disabled="busy" @click="updateChunk(chunk, editedContent, chunk.excluded)">{{ t.save }}</button></div></template><template v-else><p>{{ chunk.content }}</p><div v-if="activeVersion.status === 'DRAFT' && !selected.archived_at" class="chunk-actions"><button class="link-button" @click="editing = chunk; editedContent = chunk.content">{{ t.edit }}</button><button class="link-button" :disabled="busy" @click="updateChunk(chunk, chunk.content, !chunk.excluded)">{{ chunk.excluded ? t.include : t.exclude }}</button></div></template></article></div><div v-if="activeVersion.status === 'DRAFT' && !selected.archived_at && activeVersion.created_by !== adminId" class="approval-box"><label>{{ t.note }}<textarea v-model="reviewNote" maxlength="2000" rows="3"></textarea></label><button class="primary" :disabled="busy || chunks.every(chunk => chunk.excluded)" @click="approve">{{ t.approve }}</button></div></template></template>
    <section v-if="selected && activeVersion && !selected.archived_at" class="approval-box">
      <strong v-if="selected.current_version_id === activeVersion.id">{{ t.current }}</strong>
      <div v-if="activeVersion.status === 'STAGED'" class="retrieval-test staged-preview">
        <h3>{{ language === 'zh' ? '发布前词法预览' : 'Lexical preview before publication' }} · v{{ activeVersion.version_number }}</h3>
        <form @submit.prevent="previewStaged">
          <input v-model="previewQuery" :aria-label="t.query" :placeholder="t.query" maxlength="1000"
                 :disabled="previewBusy" @input="previewItems = null" required />
          <button class="secondary" :disabled="previewBusy || busy || !previewQuery.trim()">{{ previewBusy ? t.loading : t.search }}</button>
        </form>
        <p v-if="previewItems && !previewItems.length">{{ language === 'zh' ? '此版本无匹配内容' : 'No matches in this version' }}</p>
        <article v-for="item in previewItems || []" :key="item.source_id" class="chunk-card">
          <p>{{ item.content }}</p><small>{{ item.source_id }}</small>
        </article>
      </div>
      <div class="chunk-actions">
        <button v-if="activeVersion.status === 'APPROVED' || activeVersion.status === 'INDEXING_FAILED'" class="primary" :disabled="busy || job?.status === 'QUEUED' || job?.status === 'RUNNING'" @click="startIndex">{{ activeVersion.status === 'INDEXING_FAILED' ? t.retryIndex : t.index }}</button>
        <button v-if="activeVersion.status === 'STAGED'" class="primary" :disabled="busy" @click="publish">{{ t.publish }}</button>
      </div>
      <div v-if="job" class="job-status"><strong>{{ t.job }}: {{ statusLabel(job.status) }}</strong><span v-if="job.error_code">{{ job.error_code }}</span><button class="secondary" :disabled="busy" @click="refreshJob">{{ t.refreshJob }}</button></div>
    </section>
    <section class="approval-box retrieval-test"><h3>{{ t.retrieval }}</h3><form @submit.prevent="testRetrieval"><input v-model="query" :placeholder="t.query" maxlength="1000" required /><button class="primary" :disabled="busy">{{ t.search }}</button></form><p v-if="retrieval && !retrieval.length">{{ t.noResults }}</p><article v-for="item in retrieval || []" :key="item.source_id" class="chunk-card"><strong>{{ item.metadata.title || item.source_id }} · {{ item.metadata.publisher || '—' }}</strong><p>{{ item.content }}</p><small>{{ item.source_id }} · {{ item.metadata.retrieval_mode }}</small></article></section>
    <section class="approval-box retrieval-test"><button class="secondary" @click="toggleSettings">{{ t.settings }}</button><form v-if="showSettings && settings" class="settings-form" @submit.prevent="saveSettings"><label>{{ t.lexicalCandidates }}<input v-model.number="settings.lexical_candidates" type="number" min="1" max="20" required /></label><label>{{ t.vectorCandidates }}<input v-model.number="settings.vector_candidates" type="number" min="1" max="20" required /></label><label>{{ t.lexicalWeight }}<input v-model.number="settings.lexical_weight" type="number" min="0" max="1" step="0.01" required /></label><label>{{ t.vectorWeight }}<input v-model.number="settings.vector_weight" type="number" min="0" max="1" step="0.01" required /></label><label>{{ t.minimumSimilarity }}<input v-model.number="settings.minimum_similarity" type="number" min="0" max="1" step="0.01" required /></label><label>{{ t.rrfConstant }}<input v-model.number="settings.rrf_constant" type="number" min="1" max="1000" required /></label><div class="chunk-actions"><button type="button" class="secondary" :disabled="busy" @click="resetSettings">{{ t.reset }}</button><button class="primary" :disabled="busy">{{ t.save }}</button></div></form></section>
    <section class="approval-box retrieval-test"><button class="secondary" :disabled="busy" @click="toggleJobHistory">{{ showJobs ? t.hideJobs : t.jobHistory }}</button><template v-if="showJobs"><label class="job-filter">{{ jobStatusFilterLabel }} <select v-model="jobStatus" :aria-label="jobStatusFilterLabel" :disabled="busy" @change="jobPage = 1; loadJobHistory()"><option value="">{{ allJobStatusesLabel }}</option><option v-for="status in ['QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED']" :key="status" :value="status">{{ statusLabel(status) }}</option></select></label><button class="secondary" :disabled="busy" @click="loadJobHistory">{{ t.refresh }}</button><div class="table-wrap"><table><thead><tr><th>ID</th><th>{{ t.version }}</th><th>{{ t.job }}</th><th>{{ t.jobError }}</th></tr></thead><tbody><tr v-for="item in jobHistory.items" :key="item.id"><td>{{ item.id }}</td><td>{{ item.version_id }}</td><td>{{ statusLabel(item.status) }}</td><td>{{ item.error_code || '—' }}</td></tr><tr v-if="!jobHistory.items.length"><td colspan="4" class="empty">{{ t.empty }}</td></tr></tbody></table></div><div class="chunk-actions"><button class="secondary" :disabled="busy || jobPage <= 1" @click="jobPage--; loadJobHistory()">←</button><span>{{ jobPage }} / {{ Math.max(1, Math.ceil(jobHistory.total / 20)) }}</span><button class="secondary" :disabled="busy || jobPage * 20 >= jobHistory.total" @click="jobPage++; loadJobHistory()">→</button></div></template></section>
    <div v-if="showForm" class="modal-backdrop" @click.self="showForm = false"><section class="modal" role="dialog" aria-modal="true" :aria-label="versionMode ? t.newVersion : t.add"><h2>{{ versionMode ? t.newVersion : t.add }}</h2><form @submit.prevent="submit"><template v-if="!versionMode"><label>{{ t.title }}<input v-model.trim="title" required maxlength="250" /></label><label>{{ t.publisher }}<input v-model.trim="publisher" required maxlength="250" /></label><label>{{ t.language }}<select v-model="docLanguage"><option value="en">English</option><option value="zh">中文</option></select></label><label>{{ t.source }}<input v-model.trim="sourceUrl" type="url" maxlength="1000" /></label></template><label>{{ t.file }}<input ref="fileInput" type="file" accept=".md,text/markdown,text/plain" @change="readFile" /></label><label>{{ t.markdown }}<textarea v-model="markdown" @input="editMarkdown" required maxlength="2000000" rows="10"></textarea></label><div class="modal-actions"><button type="button" class="secondary" @click="showForm = false">{{ t.cancel }}</button><button class="primary" :disabled="busy">{{ t.upload }}</button></div></form></section></div>
  </div>
</template>

<style scoped>
.staged-preview{width:100%;min-width:0}
.knowledge-hint{background:#e7f3f1;color:#176c69;padding:13px 16px;border-radius:9px;font-size:13px;margin:0 0 20px}.clickable{cursor:pointer}.clickable:hover{background:#f8fafc}.knowledge-head{display:flex;justify-content:space-between;gap:12px}.knowledge h2{font-size:25px;letter-spacing:-.04em;margin:25px 0 8px}.knowledge h2+p{color:#748399;font-size:13px}.knowledge a{color:#176c69}.version-tabs{display:flex;gap:7px;overflow:auto;margin:24px 0 18px}.version-tabs button{border:1px solid #d2dce6;background:#fff;color:#60718a;padding:10px 16px;border-radius:9px;white-space:nowrap}.version-tabs button.active{background:#e7f3f1;border-color:#176c69;color:#176c69}.review-strip{display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;color:#7a899b;font-size:12px}.knowledge-section{margin-top:27px}.knowledge-section h3{font-size:17px}.chunk-card{background:#fff;border:1px solid #e3e9f1;border-radius:12px;padding:18px;margin:12px 0}.chunk-card.excluded{opacity:.6}.chunk-meta{display:flex;justify-content:space-between;font-size:12px;color:#748399}.chunk-card p{line-height:1.65;white-space:pre-wrap;overflow-wrap:anywhere}.chunk-card textarea{width:100%;margin-top:15px}.chunk-actions{display:flex;justify-content:flex-end;gap:10px}.approval-box{background:#fff;border:1px solid #e3e9f1;border-radius:12px;padding:20px;margin:24px 0;display:grid;gap:15px;justify-items:end}.approval-box label,.approval-box textarea{width:100%}.knowledge .modal{max-width:650px}.knowledge .modal form{max-height:70vh;overflow:auto;padding-right:4px}.knowledge .modal textarea{width:100%}
.job-status{display:flex;gap:12px;align-items:center;flex-wrap:wrap}.retrieval-test{justify-items:stretch}.retrieval-test form{display:flex;gap:10px;width:100%}.retrieval-test input{flex:1;min-width:0}
.retrieval-test .settings-form{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:14px}.settings-form label{display:grid;gap:6px}.settings-form .chunk-actions{grid-column:1/-1}
</style>
