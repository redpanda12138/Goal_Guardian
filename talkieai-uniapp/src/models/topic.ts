export interface Topic {
  id: string;
  name: string;
  image_url: string;
  level: string;
  completed: string;
}
export interface TopicGroup { id: string; name: string; topics: Topic[]; }
export interface TopicDetail extends Topic {
  description: string;
  main_targets: { id: string; description: string }[];
  trial_targets: { id: string; description: string }[];
}
export interface TopicHistory {
  topic: { id: string; topic: string; image_url: string };
  topic_id: string;
  session_id: string;
  create_time: string;
  completed: string;
}
export interface TopicCompletion {
  main_target_completed_count: number;
  trial_target_completed_count: number;
  main_target_count: number;
  trial_target_count: number;
  content_score: number;
  word_count: number;
  suggestion: string;
}
export interface TopicPhrase { id: string; phrase: string; phrase_translation: string; }
export interface CustomTopicInput { my_role: string; ai_role: string; topic: string; }
export interface CustomTopic extends CustomTopicInput { id: string; }
