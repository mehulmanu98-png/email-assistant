import { shouldHandleSessionExpiry } from "./sessionExpiry.mjs";
const API = "/api";
async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const response = await fetch(API + path, {
    credentials: "include",
    headers: { "Content-Type": "application/json", ...(options.headers || {}) },
    ...options
  });
  const data = await response.json().catch(() => ({ detail: "Unexpected server response" }));
  if (!response.ok) {
    if (shouldHandleSessionExpiry(response.status, path)) {
      window.dispatchEvent(new Event("email-assistant:session-expired"));
    }
    throw new Error(data.detail || "Request failed");
  }
  return data as T;
}
export const api = {
  health: () => request<any>("/health"),
  activityLogs: () => request<any[]>("/activity"),
  logActivity: (message:string) => request<any>("/activity",{method:"POST",body:JSON.stringify({message})}),
  emailAIAssist: (id:number,data:any) => request<any>("/messages/"+id+"/ai-assist",{method:"POST",body:JSON.stringify(data)}),
  me: () => request<{id:number; email:string}>("/auth/me"),
  login: (email:string,password:string) => request<{email:string}>("/auth/login",{method:"POST",body:JSON.stringify({email,password})}),
  logout: () => request("/auth/logout",{method:"POST"}),
  logoutAll: () => request<{ok:boolean;sessions_revoked:boolean}>("/auth/logout-all",{method:"POST"}),
  accounts: () => request<any[]>("/accounts"),
  settings: () => request<any>("/settings"),
  updateSettings: (data:any) => request<any>("/settings",{method:"PATCH",body:JSON.stringify(data)}),
  addAccount: (email:string,app_password:string) => request<any>("/accounts",{method:"POST",body:JSON.stringify({provider:"icloud",email,app_password})}),
  disconnectAccount: (id:number) => request<any>("/accounts/"+id,{method:"DELETE"}),
  messages: (q:string,folder="inbox") => request<any[]>("/messages?q="+encodeURIComponent(q)+"&folder="+encodeURIComponent(folder)),
  message: (id:number) => request<any>("/messages/"+id),
  thread: (id:number) => request<any>("/messages/"+id+"/thread"),
  attachments: (id:number) => request<any>("/messages/"+id+"/attachments"),
  summarizeAttachments: (id:number,indexes:number[]) => request<any>("/messages/"+id+"/attachments/summary",{method:"POST",body:JSON.stringify({attachment_indexes:indexes})}),
  attachmentUrl: (id:number,index:number,inline=false) => API+"/messages/"+id+"/attachments/"+index+(inline?"?inline=true":""),
  markRead: (id:number) => request<any>("/messages/"+id+"/read",{method:"POST"}),
  setReadState: (id:number,is_read:boolean) => request<any>("/messages/"+id+"/read-state",{method:"POST",body:JSON.stringify({is_read})}),
  emailActionStatus: (id:number) => request<any>("/email-actions/"+id),
  setStarred: (id:number,is_read:boolean) => request<any>("/messages/"+id+"/star",{method:"POST",body:JSON.stringify({is_read})}),
  trash: (id:number) => request<any>("/messages/"+id,{method:"DELETE"}),
  block: (id:number) => request<any>("/messages/"+id+"/block",{method:"POST"}),
  blockedSenders: () => request<any[]>("/blocked-senders"),
  unblockSender: (id:number) => request<any>("/blocked-senders/"+id,{method:"DELETE"}),
  createDraft: (id:number) => request<any>("/messages/"+id+"/draft",{method:"POST"}),
  saveDraft: (id:number,data:any) => request<any>("/drafts/"+id,{method:"PATCH",body:JSON.stringify(data)}),
  sendDraft: (id:number,updated_at:string) => request<any>("/drafts/"+id+"/send",{method:"POST",body:JSON.stringify({confirm_send:true,expected_updated_at:updated_at})}),
  outboundDrafts: () => request<any[]>("/outbound-drafts"),
  sentItems: () => request<any[]>("/sent"),
  readReceipts: () => request<any[]>("/read-receipts"),
  createOutboundDraft: (data:any) => request<any>("/outbound-drafts",{method:"POST",body:JSON.stringify(data)}),
  saveOutboundDraft: (id:number,data:any) => request<any>("/outbound-drafts/"+id,{method:"PATCH",body:JSON.stringify(data)}),
  sendOutboundDraft: (id:number,updated_at:string) => request<any>("/outbound-drafts/"+id+"/send",{method:"POST",body:JSON.stringify({confirm_send:true,expected_updated_at:updated_at})}),
  createForwardDraft: (messageId:number) => request<any>("/messages/"+messageId+"/forward",{method:"POST"}),
  saveForwardDraft: (id:number,data:any) => request<any>("/forward-drafts/"+id,{method:"PATCH",body:JSON.stringify(data)}),
  sendForwardDraft: (id:number,updated_at:string) => request<any>("/forward-drafts/"+id+"/send",{method:"POST",body:JSON.stringify({confirm_send:true,expected_updated_at:updated_at})}),
  sync: () => request<any>("/sync",{method:"POST"}),
  syncOne: (id:number) => request<any>("/sync/"+id,{method:"POST"}),
  syncJobs: () => request<any[]>("/sync/jobs"),
  appleDevices: () => request<any[]>("/apple/devices"),
  createAppleEnrollment: (device_name:string) => request<any>("/apple/devices/enrollment",{method:"POST",body:JSON.stringify({device_name})}),
  revokeAppleDevice: (id:number) => request<any>("/apple/devices/"+id,{method:"DELETE"}),
  appleCommands: () => request<any[]>("/apple/commands"),
  queueAppleCommand: (data:any) => request<any>("/apple/commands",{method:"POST",body:JSON.stringify(data)}),
  retryAppleCommand: (id:number) => request<any>("/apple/commands/"+id+"/retry",{method:"POST"}),
  cancelAppleCommand: (id:number) => request<any>("/apple/commands/"+id,{method:"DELETE"}),
  followups: () => request<any[]>("/followups"),
  createFollowup: (data:any) => request<any>("/followups",{method:"POST",body:JSON.stringify(data)}),
  updateFollowup: (id:number,data:any) => request<any>("/followups/"+id,{method:"PATCH",body:JSON.stringify(data)}),
  completeFollowup: (id:number) => request<any>("/followups/"+id+"/complete",{method:"PATCH"}),
  snoozeFollowup: (id:number,until:string) => request<any>("/followups/"+id+"/snooze?until="+encodeURIComponent(until),{method:"PATCH"}),
  removeFollowup: (id:number) => request<any>("/followups/"+id,{method:"DELETE"}),
  tasks: () => request<any[]>("/tasks"),
  addTask: (data:any) => request<any>("/tasks",{method:"POST",body:JSON.stringify(data)}),
  priority: (id:number,priority:string|null) => request<any>("/tasks/"+id+"/priority",{method:"PATCH",body:JSON.stringify(priority?{priority}:{automatic:true})}),
  cancelTask: (id:number) => request<any>("/tasks/"+id+"/cancel",{method:"PATCH"}),
  conversations: () => request<any[]>("/conversations"),
  newConversation: (title:string) => request<any>("/conversations",{method:"POST",body:JSON.stringify({title})}),
  conversation: (id:number) => request<any>("/conversations/"+id),
  emailThreadLink: (messageId:number) => request<any>("/messages/"+messageId+"/conversation"),
  linkEmailThread: (messageId:number,conversationId:number,auto_update=true) => request<any>("/messages/"+messageId+"/conversation",{method:"POST",body:JSON.stringify({conversation_id:conversationId,auto_update})}),
  unlinkEmailThread: (messageId:number) => request<any>("/messages/"+messageId+"/conversation",{method:"DELETE"}),
  sendMessage: (id:number,content:string) => request<any>("/conversations/"+id+"/messages",{method:"POST",body:JSON.stringify({content})})
};
