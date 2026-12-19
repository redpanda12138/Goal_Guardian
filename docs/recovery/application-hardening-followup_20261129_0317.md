# Application hardening follow-up

Date: 2026-11-29 (Asia/Singapore).
Scope: application recovery branch; no dissertation changes or synchronization.

## Completed

- Legacy `/mas/sessions/message` selects one agent and does not forward the same turn to a different agent after a timeout, transport exception or HTTP error. Successful route boundaries remain SOA 1–6, GRA 7–13 and SCA 14 onward. Graph/adaptive routing is unchanged.
- The old expected-failure test was environment-dependent: the developer's graph switch could divert it before the legacy path. The replacement fixture disables graph/shadow allocation for these legacy tests. Six failure cases reproduced duplicate forwarding before the fix; all 32 focused tests now pass, including successful boundary cases.
- Full main-backend suite: 200 passed, 1 skipped. The skip is the PostgreSQL recovery probe requiring a dedicated database. There are no expected failures remaining in this suite. These are offline tests, not deployed validation. PYTHONUTF8=1 is required in this Windows environment. Sandbox test collection stalled; identical tests completed outside the sandbox.
- Frontend test command: 29 passed. H5 production build: passed with existing Sass deprecation warnings.
- Enabled allowJs for the existing mixed JavaScript/TypeScript Vue source tree. TS6504 paths are Vue virtual JavaScript files, not physical generated files to delete. Strict TypeScript options were retained; no error suppression or application exclusion was introduced.
- Narrowed optional review arrays through stable local variables, eliminating seven dashboard diagnostics without changing empty-data behavior.
- Chat template now reads auto_text_shadow from accountSetting instead of the messages array, eliminating its diagnostic.
- Created and verified a same-disk archive containing all 143 previously inventoried server evidence files. Each extracted archive entry matches its SHA-256. See evidence-backup-verification_20261129_0310.json. The archive remains local and contains no dissertation material. Copy it to a separate trusted disk or private storage for off-device protection; it was not uploaded to the public repository.

## Type-check debt remains open

`npm run type-check` now reaches actual application diagnostics, but exits 2. Initial diagnostics after allowing JS: 131 across 32 files; remaining: 123 across 29 files. The broader legacy-page cleanup was not included in this increment. A question about expansion was presented; this increment follows the stated default of fixing the dashboard/main-chat issues and recording the remaining debt.

The remaining errors include shared speech and chat components as well as legacy topic/language-learning pages. Therefore this is not a claim that the complete GoalGuardian dependency tree passes type checking. No scoped green command replaces the failing full-project gate.

| File | Diagnostics |
| --- | ---: |
| `src/axios/axiosServer.ts` | 1 |
| `src/axios/axiosService.ts` | 1 |
| `src/components/FunctionalText.vue` | 2 |
| `src/components/MessageSpeech.vue` | 2 |
| `src/components/Speech.vue` | 2 |
| `src/components/VoiceRecognition.vue` | 2 |
| `src/components/WordAnalysisPopup.vue` | 3 |
| `src/components/audioPlayerExecuter.ts` | 1 |
| `src/components/speechExecuter.ts` | 3 |
| `src/main.ts` | 1 |
| `src/models/chat.ts` | 1 |
| `src/pages/chat/components/CommonAudioPlayer.vue` | 3 |
| `src/pages/chat/components/MessageContent.vue` | 4 |
| `src/pages/chat/components/MessageGrammar.vue` | 10 |
| `src/pages/chat/components/MessageGrammarPopup.vue` | 8 |
| `src/pages/chat/components/MessagePronunciation.vue` | 2 |
| `src/pages/chat/components/Prompt.vue` | 2 |
| `src/pages/chat/components/PromptPopup.vue` | 1 |
| `src/pages/chat/components/TranslationPopup.vue` | 3 |
| `src/pages/chat/components/WordDetail.vue` | 6 |
| `src/pages/index/components/Topics.vue` | 10 |
| `src/pages/index/switchRole.vue` | 1 |
| `src/pages/login/index.vue` | 3 |
| `src/pages/my/learnLanguage.vue` | 2 |
| `src/pages/topic/completion.vue` | 13 |
| `src/pages/topic/history.vue` | 9 |
| `src/pages/topic/index.vue` | 11 |
| `src/pages/topic/phrase.vue` | 9 |
| `src/pages/topic/topicCreate.vue` | 7 |

## Remaining actions

1. Resolve shared voice/chat types and legacy-page diagnostics before claiming a full type-check pass. Errors include missing model/API members, nullable component refs and platform declarations; do not fabricate endpoints or silence errors.
2. The legacy fix prevents automatic cross-agent retries within one request. It does not establish exactly-once behavior for manual resends or uncertain remote commits; refresh/reconcile the session before retrying.
3. Complete native-device validation and increment the client build number as appropriate before publication. No main merge, release or deployment was performed in this increment.
4. Investigate old server disk/snapshot availability independently; the local evidence archive is not a database or upload-volume backup.

## Remaining diagnostic snapshot

```text
src/axios/axiosServer.ts(1,1): error TS1208: 'axiosServer.ts' cannot be compiled under '--isolatedModules' because it is considered a global script file. Add an import, export, or an empty 'export {}' statement to make it a module.
src/axios/axiosService.ts(1,1): error TS1208: 'axiosService.ts' cannot be compiled under '--isolatedModules' because it is considered a global script file. Add an import, export, or an empty 'export {}' statement to make it a module.
src/components/audioPlayerExecuter.ts(44,25): error TS2304: Cannot find name 'wx'.
src/components/FunctionalText.vue(149,7): error TS18047: 'wordAnalysisPopup.value' is possibly 'null'.
src/components/FunctionalText.vue(156,5): error TS18047: 'audioPlayRef.value' is possibly 'null'.
src/components/MessageSpeech.vue(95,17): error TS7031: Binding element 'voiceFileName' implicitly has an 'any' type.
src/components/MessageSpeech.vue(107,22): error TS2339: Property 'remainingTime' does not exist on type '{ start: boolean; processing: boolean; completed: boolean; voiceFileName: string | null; }'.
src/components/Speech.vue(91,17): error TS7031: Binding element 'voiceFileName' implicitly has an 'any' type.
src/components/Speech.vue(99,22): error TS2339: Property 'remainingTime' does not exist on type '{ start: boolean; processing: boolean; completed: boolean; voiceFileName: null; }'.
src/components/speechExecuter.ts(387,5): error TS2322: Type 'RecorderManager' is not assignable to type 'null'.
src/components/speechExecuter.ts(486,39): error TS2339: Property 'stop' does not exist on type 'never'.
src/components/speechExecuter.ts(530,5): error TS18047: 'self.recorder.wxRecorderManager' is possibly 'null'.
src/components/VoiceRecognition.vue(58,17): error TS7031: Binding element 'voiceFileName' implicitly has an 'any' type.
src/components/VoiceRecognition.vue(176,9): error TS2322: Type '(err: any) => void' is not assignable to type '() => void'.
src/components/WordAnalysisPopup.vue(42,9): error TS2591: Cannot find name 'process'. Do you need to install type definitions for node? Try `npm i --save-dev @types/node` and then add 'node' to the types field in your tsconfig.
src/components/WordAnalysisPopup.vue(48,5): error TS18047: 'wordAnalysisPopup.value' is possibly 'null'.
src/components/WordAnalysisPopup.vue(61,5): error TS18047: 'wordAnalysisPopup.value' is possibly 'null'.
src/main.ts(17,23): error TS2304: Cannot find name 'wx'.
src/models/chat.ts(1,1): error TS1208: 'chat.ts' cannot be compiled under '--isolatedModules' because it is considered a global script file. Add an import, export, or an empty 'export {}' statement to make it a module.
src/pages/chat/components/CommonAudioPlayer.vue(14,48): error TS2339: Property 'src' does not exist on type 'never'.
src/pages/chat/components/CommonAudioPlayer.vue(15,33): error TS2339: Property 'stop' does not exist on type 'never'.
src/pages/chat/components/CommonAudioPlayer.vue(56,5): error TS2322: Type 'InnerAudioContext' is not assignable to type 'null'.
src/pages/chat/components/MessageContent.vue(147,5): error TS2769: No overload matches this call.
src/pages/chat/components/MessageContent.vue(163,3): error TS18047: 'messageGrammarRef.value' is possibly 'null'.
src/pages/chat/components/MessageContent.vue(177,5): error TS18047: 'functionalTextRef.value' is possibly 'null'.
src/pages/chat/components/MessageContent.vue(196,3): error TS2304: Cannot find name 'handleHint'.
src/pages/chat/components/MessageGrammar.vue(5,41): error TS2339: Property 'is_correct' does not exist on type 'never'.
src/pages/chat/components/MessageGrammar.vue(11,77): error TS2339: Property 'original' does not exist on type 'never'.
src/pages/chat/components/MessageGrammar.vue(17,38): error TS2339: Property 'correct_content' does not exist on type 'never'.
src/pages/chat/components/MessageGrammar.vue(21,41): error TS2339: Property 'error_reason' does not exist on type 'never'.
src/pages/chat/components/MessageGrammar.vue(24,36): error TS2339: Property 'error_reason' does not exist on type 'never'.
src/pages/chat/components/MessageGrammar.vue(27,41): error TS2339: Property 'better' does not exist on type 'never'.
src/pages/chat/components/MessageGrammar.vue(33,40): error TS2339: Property 'better' does not exist on type 'never'.
src/pages/chat/components/MessageGrammar.vue(43,58): error TS2339: Property 'better' does not exist on type 'never'.
src/pages/chat/components/MessageGrammar.vue(48,70): error TS2339: Property 'better' does not exist on type 'never'.
src/pages/chat/components/MessageGrammar.vue(52,54): error TS2339: Property 'better' does not exist on type 'never'.
src/pages/chat/components/MessageGrammarPopup.vue(66,7): error TS2591: Cannot find name 'process'. Do you need to install type definitions for node? Try `npm i --save-dev @types/node` and then add 'node' to the types field in your tsconfig.
src/pages/chat/components/MessageGrammarPopup.vue(81,7): error TS18047: 'wordDetailRef.value' is possibly 'null'.
src/pages/chat/components/MessageGrammarPopup.vue(97,9): error TS18047: 'messagePronunciationRef.value' is possibly 'null'.
src/pages/chat/components/MessageGrammarPopup.vue(101,9): error TS18047: 'messageGrammarRef.value' is possibly 'null'.
src/pages/chat/components/MessageGrammarPopup.vue(108,3): error TS18047: 'grammarPopup.value' is possibly 'null'.
src/pages/chat/components/MessageGrammarPopup.vue(123,3): error TS18047: 'grammarPopup.value' is possibly 'null'.
src/pages/chat/components/MessageGrammarPopup.vue(128,9): error TS18047: 'messagePronunciationRef.value' is possibly 'null'.
src/pages/chat/components/MessageGrammarPopup.vue(130,9): error TS18047: 'messageGrammarRef.value' is possibly 'null'.
src/pages/chat/components/MessagePronunciation.vue(6,62): error TS2339: Property 'pronunciation_score' does not exist on type 'never'.
src/pages/chat/components/MessagePronunciation.vue(19,60): error TS2339: Property 'teacher_avatar' does not exist on type 'number'.
src/pages/chat/components/Prompt.vue(33,5): error TS18047: 'promotPopupRef.value' is possibly 'null'.
src/pages/chat/components/Prompt.vue(37,5): error TS18047: 'translationPopupRef.value' is possibly 'null'.
src/pages/chat/components/PromptPopup.vue(57,7): error TS2591: Cannot find name 'process'. Do you need to install type definitions for node? Try `npm i --save-dev @types/node` and then add 'node' to the types field in your tsconfig.
src/pages/chat/components/TranslationPopup.vue(60,7): error TS2591: Cannot find name 'process'. Do you need to install type definitions for node? Try `npm i --save-dev @types/node` and then add 'node' to the types field in your tsconfig.
src/pages/chat/components/TranslationPopup.vue(111,3): error TS18047: 'translationPopup.value' is possibly 'null'.
src/pages/chat/components/TranslationPopup.vue(119,3): error TS18047: 'translationPopup.value' is possibly 'null'.
src/pages/chat/components/WordDetail.vue(17,60): error TS2339: Property 'original' does not exist on type 'never'.
src/pages/chat/components/WordDetail.vue(18,73): error TS2339: Property 'original' does not exist on type 'never'.
src/pages/chat/components/WordDetail.vue(21,55): error TS2339: Property 'original' does not exist on type 'never'.
src/pages/chat/components/WordDetail.vue(26,27): error TS2339: Property 'phonetic' does not exist on type 'never'.
src/pages/chat/components/WordDetail.vue(30,25): error TS2339: Property 'translation' does not exist on type 'never'.
src/pages/chat/components/WordDetail.vue(79,30): error TS2339: Property 'original' does not exist on type 'never'.
src/pages/index/components/Topics.vue(29,66): error TS2339: Property 'id' does not exist on type 'number'.
src/pages/index/components/Topics.vue(30,68): error TS2339: Property 'id' does not exist on type 'number'.
src/pages/index/components/Topics.vue(31,60): error TS2339: Property 'name' does not exist on type 'number'.
src/pages/index/components/Topics.vue(36,63): error TS2339: Property 'id' does not exist on type 'never'.
src/pages/index/components/Topics.vue(37,44): error TS2339: Property 'image_url' does not exist on type 'never'.
src/pages/index/components/Topics.vue(37,87): error TS2339: Property 'image_url' does not exist on type 'never'.
src/pages/index/components/Topics.vue(39,60): error TS2339: Property 'name' does not exist on type 'never'.
src/pages/index/components/Topics.vue(43,77): error TS2339: Property 'level' does not exist on type 'never'.
src/pages/index/components/Topics.vue(44,61): error TS2339: Property 'id' does not exist on type 'never'.
src/pages/index/components/Topics.vue(47,65): error TS2339: Property 'completed' does not exist on type 'never'.
src/pages/index/switchRole.vue(51,27): error TS2306: File '<project>/talkieai-uniapp/src/models/chat.ts' is not a module.
src/pages/login/index.vue(56,26): error TS7016: Could not find a declaration file for module 'fingerprintjs2'. '<project>/talkieai-uniapp/node_modules/fingerprintjs2/fingerprint2.js' implicitly has an 'any' type.
src/pages/login/index.vue(157,21): error TS7006: Parameter 'components' implicitly has an 'any' type.
src/pages/login/index.vue(158,35): error TS7006: Parameter 'component' implicitly has an 'any' type.
src/pages/my/learnLanguage.vue(3,34): error TS2339: Property 'redirectType' does not exist on type '{ $: ComponentInternalInstance; $data: {}; $props: Partial<{}> & Omit<{} & VNodeProps & AllowedComponentProps & ComponentCustomProps, never>; ... 11 more ...; $watch<T extends string | ((...args: any) => any)>(source: T, cb: T extends (...args: any) => infer R ? (args_0: R, args_1: R, args_2: OnCleanup) => any : (ar...'.
src/pages/my/learnLanguage.vue(14,33): error TS2339: Property 'label' does not exist on type 'never'.
src/pages/topic/completion.vue(17,45): error TS2339: Property 'main_target_completed_count' does not exist on type 'never'.
src/pages/topic/completion.vue(17,88): error TS2339: Property 'trial_target_completed_count' does not exist on type 'never'.
src/pages/topic/completion.vue(18,46): error TS2339: Property 'main_target_count' does not exist on type 'never'.
src/pages/topic/completion.vue(18,79): error TS2339: Property 'trial_target_count' does not exist on type 'never'.
src/pages/topic/completion.vue(23,65): error TS2339: Property 'content_score' does not exist on type 'never'.
src/pages/topic/completion.vue(27,65): error TS2339: Property 'word_count' does not exist on type 'never'.
src/pages/topic/completion.vue(33,33): error TS2339: Property 'suggestion' does not exist on type 'never'.
src/pages/topic/completion.vue(65,76): error TS2306: File '<project>/talkieai-uniapp/src/models/chat.ts' is not a module.
src/pages/topic/completion.vue(85,9): error TS18048: 'props' is possibly 'undefined'.
src/pages/topic/completion.vue(86,30): error TS18048: 'props' is possibly 'undefined'.
src/pages/topic/completion.vue(88,14): error TS18048: 'props' is possibly 'undefined'.
src/pages/topic/completion.vue(88,29): error TS18048: 'props' is possibly 'undefined'.
src/pages/topic/completion.vue(103,53): error TS7006: Parameter 'item' implicitly has an 'any' type.
src/pages/topic/history.vue(14,74): error TS2339: Property 'topic' does not exist on type 'never'.
src/pages/topic/history.vue(18,48): error TS2339: Property 'topic' does not exist on type 'never'.
src/pages/topic/history.vue(21,48): error TS2339: Property 'create_time' does not exist on type 'never'.
src/pages/topic/history.vue(24,98): error TS2339: Property 'completed' does not exist on type 'never'.
src/pages/topic/history.vue(25,61): error TS2339: Property 'completed' does not exist on type 'never'.
src/pages/topic/history.vue(66,21): error TS18048: 'props' is possibly 'undefined'.
src/pages/topic/history.vue(67,14): error TS18048: 'props' is possibly 'undefined'.
src/pages/topic/history.vue(84,19): error TS7006: Parameter 'history' implicitly has an 'any' type.
src/pages/topic/history.vue(97,23): error TS7006: Parameter 'history' implicitly has an 'any' type.
src/pages/topic/index.vue(12,68): error TS2339: Property 'image_url' does not exist on type 'never'.
src/pages/topic/index.vue(14,40): error TS2339: Property 'name' does not exist on type 'never'.
src/pages/topic/index.vue(24,40): error TS2339: Property 'description' does not exist on type 'never'.
src/pages/topic/index.vue(34,65): error TS2339: Property 'main_targets' does not exist on type 'never'.
src/pages/topic/index.vue(42,41): error TS2339: Property 'trial_targets' does not exist on type 'never'.
src/pages/topic/index.vue(42,70): error TS2339: Property 'trial_targets' does not exist on type 'never'.
src/pages/topic/index.vue(47,65): error TS2339: Property 'trial_targets' does not exist on type 'never'.
src/pages/topic/index.vue(84,20): error TS18048: 'props' is possibly 'undefined'.
src/pages/topic/index.vue(98,46): error TS18047: 'topicDetail.value' is possibly 'null'.
src/pages/topic/index.vue(104,45): error TS18047: 'topicDetail.value' is possibly 'null'.
src/pages/topic/index.vue(112,44): error TS18047: 'topicDetail.value' is possibly 'null'.
src/pages/topic/phrase.vue(3,50): error TS2339: Property 'handleBackPage' does not exist on type '{ $: ComponentInternalInstance; $data: {}; $props: Partial<{}> & Omit<{} & VNodeProps & AllowedComponentProps & ComponentCustomProps, never>; ... 11 more ...; $watch<T extends string | ((...args: any) => any)>(source: T, cb: T extends (...args: any) => infer R ? (args_0: R, args_1: R, args_2: OnCleanup) => any : (ar...'.
src/pages/topic/phrase.vue(48,30): error TS2307: Cannot find module '@/models/index' or its corresponding type declarations.
src/pages/topic/phrase.vue(54,21): error TS18048: 'props' is possibly 'undefined'.
src/pages/topic/phrase.vue(55,14): error TS18048: 'props' is possibly 'undefined'.
src/pages/topic/phrase.vue(63,26): error TS7006: Parameter 'params' implicitly has an 'any' type.
src/pages/topic/phrase.vue(71,31): error TS2339: Property 'phrase' does not exist on type 'never'.
src/pages/topic/phrase.vue(72,35): error TS2339: Property 'phrase_translation' does not exist on type 'never'.
src/pages/topic/phrase.vue(89,31): error TS2339: Property 'content' does not exist on type 'never'.
src/pages/topic/phrase.vue(90,35): error TS2339: Property 'translation' does not exist on type 'never'.
src/pages/topic/topicCreate.vue(64,76): error TS2306: File '<project>/talkieai-uniapp/src/models/chat.ts' is not a module.
src/pages/topic/topicCreate.vue(95,18): error TS2339: Property 'getMyTopics' does not exist on type '{ getTopicData: (params: any) => Promise<any>; getTopicDetail: (id: string) => Promise<any>; getTopicHistory: (id: string) => Promise<any>; createSession: (data: any) => Promise<...>; completeTopic: (data: any) => Promise<...>; getTopicCompletation: (data: any) => Promise<...>; getPhrase: (data: any) => Promise<...>...'.
src/pages/topic/topicCreate.vue(95,38): error TS7006: Parameter 'res' implicitly has an 'any' type.
src/pages/topic/topicCreate.vue(101,18): error TS2339: Property 'getTopicExample' does not exist on type '{ getTopicData: (params: any) => Promise<any>; getTopicDetail: (id: string) => Promise<any>; getTopicHistory: (id: string) => Promise<any>; createSession: (data: any) => Promise<...>; completeTopic: (data: any) => Promise<...>; getTopicCompletation: (data: any) => Promise<...>; getPhrase: (data: any) => Promise<...>...'.
src/pages/topic/topicCreate.vue(101,42): error TS7006: Parameter 'res' implicitly has an 'any' type.
src/pages/topic/topicCreate.vue(115,18): error TS2339: Property 'createTopic' does not exist on type '{ getTopicData: (params: any) => Promise<any>; getTopicDetail: (id: string) => Promise<any>; getTopicHistory: (id: string) => Promise<any>; createSession: (data: any) => Promise<...>; completeTopic: (data: any) => Promise<...>; getTopicCompletation: (data: any) => Promise<...>; getPhrase: (data: any) => Promise<...>...'.
src/pages/topic/topicCreate.vue(115,65): error TS7006: Parameter 'res' implicitly has an 'any' type.
```
