import test from 'node:test'
import assert from 'node:assert/strict'
import fs from 'node:fs'
import vm from 'node:vm'
import ts from 'typescript'
import { ref } from 'vue'

function loadModule(source, imports, globals = {}) {
  const output = ts.transpileModule(source, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020 },
  }).outputText
  const exports = {}
  vm.runInNewContext(output, { exports, require: name => {
    assert.ok(name in imports, `Unexpected dependency: ${name}`)
    return imports[name]
  }, ...globals })
  return exports
}

test('custom topic requests use the existing authenticated backend routes', async () => {
  const calls = []
  const api = loadModule(fs.readFileSync(new URL('../src/api/topic.ts', import.meta.url), 'utf8'), {
    '@/axios/api': { default: (...args) => { calls.push(args); return Promise.resolve({ data: [] }) } },
  }).default
  const input = { my_role: 'Student', ai_role: 'Chef', topic: 'Cooking' }
  await api.getMyTopics()
  await api.getTopicExample()
  await api.createTopic(input)
  assert.deepEqual(calls.map(args => Array.from(args)), [
    ['/topics/custom', 'GET', null, false],
    ['/topics/random', 'GET', null, false],
    ['/topics/custom', 'POST', input, true],
  ])
})

function page(createTopic) {
  const sfc = fs.readFileSync(new URL('../src/pages/topic/topicCreate.vue', import.meta.url), 'utf8')
  const script = sfc.match(/<script setup lang="ts">([\s\S]*?)<\/script>/)[1]
  const toasts = []
  const exports = loadModule(script + '\nexport { randomInput, myTopics, saving, createTopic };', {
    vue: { ref }, '@dcloudio/uni-app': { onLoad() {} },
    '@/api/topic': { default: { createTopic } },
  }, { uni: { showToast: payload => toasts.push(payload) } })
  return { ...exports, toasts, sfc }
}

test('typed input is saved and shown without navigating to an unsupported chat', async () => {
  let received
  const state = page(async input => { received = input; return { data: 'topic-1' } })
  for (const field of ['my_role', 'ai_role', 'topic']) {
    assert.ok(state.sfc.includes(`v-model="randomInput.${field}"`))
  }
  state.randomInput.value = { my_role: ' Student ', ai_role: 'Chef', topic: 'Cooking' }
  await state.createTopic()
  assert.equal(received.my_role, 'Student')
  assert.equal(state.myTopics.value[0].id, 'topic-1')
  assert.equal(state.saving.value, false)
  assert.equal(state.toasts.at(-1).title, '话题已保存')
})

test('blank inputs do not issue a save request', async () => {
  let calls = 0
  const state = page(async () => { calls++; return { data: 'unexpected' } })
  state.randomInput.value = { my_role: '   ', ai_role: 'Chef', topic: 'Cooking' }
  await state.createTopic()
  assert.equal(calls, 0)
  assert.equal(state.myTopics.value.length, 0)
})

test('duplicate clicks are blocked and a failed save can be retried', async () => {
  let rejectSave
  let calls = 0
  const state = page(() => {
    calls++
    return new Promise((_resolve, reject) => { rejectSave = reject })
  })
  state.randomInput.value = { my_role: 'Student', ai_role: 'Chef', topic: 'Cooking' }
  const pending = state.createTopic()
  await state.createTopic()
  assert.equal(calls, 1)
  rejectSave(new Error('offline'))
  await pending
  assert.equal(state.saving.value, false)
  assert.equal(state.myTopics.value.length, 0)
  const retry = state.createTopic()
  assert.equal(calls, 2)
  rejectSave(new Error('still offline'))
  await retry
})
