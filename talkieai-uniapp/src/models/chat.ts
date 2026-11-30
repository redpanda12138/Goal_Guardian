import type { Session } from "./models";
export type { Message, MessagePage } from "./models";
export interface MessageSession extends Session {
  speech_role_name: string;
  avatar: string;
  topic_id: string;
}
export interface Role {
  id: string;
  local_name: string;
  short_name: string;
  avatar?: string;
  gender: string;
  styles: { label: string; value: string }[];
}
