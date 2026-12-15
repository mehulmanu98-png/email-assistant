# Email Assistant — Functional Specification

**Status:** Agreed product requirements  
**Accounts:** Multiple iCloud Mail and Gmail accounts  
**AI preference:** ChatGPT / OpenAI models  
**Processing:** Cloud backend  
**Dashboard:** Responsive browser interface for Mac and iPhone  
**Notifications:** None

## 1. Default email card presentation

The dashboard must show summaries by default, not the full original email body.

Each email card must show two distinct sections:

1. **Summary of the current email** — a summary of only the selected/latest message.
2. **Summary of the entire email trail** — a separate chronological summary of the available conversation from the earliest available message through the latest message.

These summaries must never be merged into one. When a new message is received in a conversation, the current-message summary and whole-trail summary must be refreshed independently.

The card also shows sender, subject, account, date/time, read status, priority and attachment information.

## 2. Required per-email actions

### Delete Email
- Ask for confirmation.
- Move the selected message to the relevant provider's Trash.
- Do not permanently delete by default.

### Show Original Email
- The full original message is hidden by default.
- Selecting this control expands the original content inline in the selected-email panel.
- Display email HTML safely; treat message content as untrusted input.

### Create Reply
- Open an interactive ChatGPT-style reply workspace.
- ChatGPT prepares an initial draft, but the user can also write directly.
- The user can ask ChatGPT to rewrite, shorten, expand or change tone, and can manually edit the draft.
- Reply All is the default.
- The user can change recipients and switch to replying to one particular person.
- To, CC and BCC must be editable.
- A reply or Reply All must be sent from the exact email account/address that received the selected original message. Display this From value read-only/locked. Never silently use another account.
- If the original receiving account cannot send, ask the user to reconnect it.
- The final email must remain in the original conversation where the provider supports it.
- Sending an existing reply requires explicit final approval of the content and recipients.

### Block User
- Provide a sender-blocking action.
- Implement provider-level blocking/rules where supported and permitted.
- Where a provider does not expose a native blocking API, clearly label the operation as an application-level block/filter.
- Explain the effect and scope before enabling the rule.

### Add Reminder
- Accept natural-language instructions.
- Parse title, date, time and Asia/Kolkata timezone by default.
- Queue a secure command for an authorised Apple Shortcut on Mac or iPhone.
- The action is complete only after the Shortcut reports successful creation in Apple Reminders.
- Keep pending/completed/failed execution state and an email/thread reference when applicable.

### Add Note
- Accept natural-language note content.
- Queue a secure command for an authorised Apple Shortcut.
- The action is complete only after the Shortcut reports successful creation in Apple Notes.
- Keep execution state and a source email/thread reference where applicable.

### Update a particular ChatGPT chat
- Let the user select a destination application-managed AI conversation and send the email/thread context to it.
- Automatically append new messages to the linked application-managed AI conversation when they arrive.
- Do not claim that the ordinary ChatGPT history sidebar can be directly modified unless a supported ChatGPT Apps capability is verified.

### Forward
- Open a forward composer.
- Allow recipient, CC and BCC editing and an optional message.
- Default to the email account that received the selected source message.
- Preserve original message context and available attachments where supported.
- Require explicit approval before sending.

## 3. Email accounts

- Support multiple iCloud Mail accounts.
- Support multiple Gmail accounts.
- Use iCloud IMAP/SMTP where suitable and Gmail API with Google OAuth.
- Identify the source account on every message.
- New outbound email: show a From dropdown containing all connected accounts; do not preselect a default account. Ask the user to select one unless explicitly named in their command.
- Replies/Reply All: strictly use the exact account that received the selected source message. Show the From address read-only/locked.
- Forwards: use the source account by default; an explicit alternative can be selected in the forward composer.
- If a visually grouped duplicate exists across accounts, actions are scoped to the exact selected source copy.

## 4. Global product requirements

- All email synchronisation and AI processing run in the cloud.
- Responsive dashboard accessible from Mac and iPhone.
- Automatic inbox reviews initially at 08:00, 12:00 and 17:00 Asia/Kolkata; schedule is editable.
- Manual Sync Now for all accounts or an individual account.
- No push, email, WhatsApp, SMS, desktop or other proactive notifications.
- Opening an email detail in the portal marks that exact source message as read in the provider; provider confirmation is required before claiming success.
- Opening/listing, background AI analysis or attachment processing alone must not change read status.
- Read/unread state changes in Gmail/iCloud are reflected in the dashboard at the next synchronisation.
- Full conversation retrieval must disclose when source history is incomplete.
- Sync and task status are shown only inside the dashboard.

## 5. Synchronisation and duplicate handling

- First connection of each account imports the most recent 90 days of emails.
- Initial import is paginated, resumable and idempotent.
- Older messages are fetched on demand from the provider when searched/opened, subject to provider capabilities.
- After initial import, use incremental sync cursors/history rather than repeatedly importing 90 days.
- Manual Sync Now and scheduled sync use the same safe pipeline.
- Use exact provider message identities and RFC Message-ID where available.
- For cross-account duplicates, require high-confidence identity and corroborating evidence. Do not merge on subject/sender alone.
- High-confidence cross-account duplicates appear as one visual inbox entry with account labels, while retaining separate mailbox copies and independent read/delete/flag states.
- When uncertain, show entries separately.

## 6. AI summaries, priority and reply drafts

For each new incoming email:
- Generate a summary of the current email.
- Generate/update a separate summary of the entire thread.
- Extract purpose, key information, amounts, dates, deadlines, commitments, unanswered questions and required actions.
- Automatically assess priority based on urgency, time-sensitive deadlines, financial/legal/contractual exposure, operational disruption and significant commitments.
- Store a concise reason for AI-assigned priority.
- User priority overrides AI priority until reset.
- Prepare an internal AI reply draft for every incoming email in the synchronised review scope.
- For messages where replying is inappropriate (mailing list, automated sender, no-reply address or similar), create a clear "Reply not recommended" draft state with an explanation; do not invent an appropriate recipient or encourage sending.
- Drafts are stored in the Email Assistant database, not Gmail/iCloud Drafts by default.
- Drafts can be revised through chat and direct editing. Sending requires explicit approval.
- Draft creation must be idempotent and must not mark the source email read.
- Do not invent facts, commitments, prices or dates.

## 7. Attachments

- Automatically analyse relevant supported attachments when a new email is synchronised.
- Detect filename, MIME type and size.
- Use supported PDF, common image, DOCX and XLSX content as context for summaries, priority, reply drafts, follow-ups and questions.
- Keep original attachments retrievable from the provider; do not automatically download and permanently store every attachment.
- Provide **View Original Attachment** and Download actions separately from AI analysis.
- PDFs open in an in-app viewer with page navigation and zoom; images in an image viewer; supported Office formats in an original-file preview where available.
- Unsupported, encrypted, corrupted, truncated or oversized files must be identified clearly. Never claim to have analysed content that could not be read.
- Treat attachments as untrusted data. Never execute files, macros or embedded programs.
- Apply size/page/token limits and minimise temporary retention.
- Attachment preview alone must not silently change mailbox read state.

## 8. Follow-ups

- Identify commitments, deadlines, promised replies, payment dates, missing documents and actions from new email.
- Deduplicate follow-ups; update an existing task when the same commitment changes.
- Provide active views for All, Action Required and Awaiting Response; make overdue status visible.
- Each follow-up links to its source email/thread and shows task, responsible party, due/expected date and status.
- Actions: Open Email Trail, Mark Complete, Edit, Snooze, Remove from Follow-ups.
- **Remove from Follow-ups** removes only the tracking entry; never delete or alter the email, conversation or linked AI conversation.
- Mark Complete removes the item immediately from active views; do not show a Completed tab/section. Keep minimal completion history internally.
- AI can list, update, snooze, complete or remove follow-up tracking through clear commands.
- A new email must update/close related follow-ups only when the new content clearly changes or fulfils the commitment.

## 9. AI Assistant as an action-taking dashboard controller

- Understand natural-language commands and execute supported dashboard actions through authenticated backend functions.
- Examples: "Show this email as priority", "Remove this email from follow-up", "Get a task update", "Show my active tasks", "Prepare a reply", "Add a reminder".
- Resolve "this email", "this conversation" and "this task" from current selection/context.
- Low-risk, reversible actions may execute when target is unambiguous; show the result in the dashboard.
- Ask a focused clarification when target or intent is ambiguous.
- Do not claim success until backend/provider/Shortcut confirms completion.
- Use idempotency controls and record action results/timestamps without storing unnecessary email content in logs.

## 10. Automatic updates to linked AI conversations

- User can link an email thread to a persistent, application-managed Email Assistant AI conversation.
- Store provider/account/thread identity to the Email Assistant conversation ID mapping in the application's own database.
- On arrival of a new email in that thread, detect the message, prevent duplicates, append it once to the linked application-managed conversation, refresh both summaries and reassess follow-ups.
- Supply the required conversation history/context to the authorised SIWC model request when a response is needed; do not depend on paid OpenAI Conversation APIs or a native ChatGPT conversation ID.
- The linked AI conversation should show source sender, account, received time and thread reference.
- If no link exists, do not guess; ask the user to link or create a conversation.
- User can disable automatic updates per thread/account.
- Automatic context updates must not send email or perform consequential actions.
- This is an Email Assistant-managed conversation, not arbitrary modification of a regular ChatGPT history chat or access to ChatGPT memories.

## 11. AI-assigned tasks and independent cloud execution — approved

The AI Assistant supports multi-step tasks delegated in natural language, separate from email follow-up records.

### Independent execution
- Once accepted, a task must continue processing in the cloud even when the user closes the dashboard, closes the browser, switches devices, or leaves the related ChatGPT conversation.
- The task must not depend on an open browser tab or the user's Mac being switched on.
- Use durable database-backed job/task records and a cloud worker/queue. Do not rely on an in-memory process or client-side timers.
- The worker orchestrates finite steps and calls the configured OpenAI model as needed; do not imply a model is continuously running in the background by itself.
- Progress, current step, completed steps, pending steps, blockers, timestamps and errors must be saved server-side.
- Tasks must survive worker restarts/deployments and resume safely from the last confirmed checkpoint.
- Use idempotency keys, retry policies with backoff, bounded retries and failure states to prevent duplicate side effects.
- Task states: Queued, In Progress, Waiting for User, Completed, Failed, and Cancelled.
- If a task needs a user decision, missing information, account reconnection, or approval for a consequential operation, pause at **Waiting for User** and explain what is needed. Resume after the user responds.
- User can inspect progress, request an update, pause or cancel eligible tasks from the dashboard.
- Do not claim background progress unless a worker is actually executing and task state has been persisted.
- No push/email/WhatsApp/desktop notifications; progress is visible only when the user visits the dashboard.

### Task status updates
When asked for a task update, report the real saved state, completed work, remaining work, latest checkpoint, blockers, and the next step. If the task is queued or waiting, say so plainly.

### Safety boundary
Automatic background execution does not grant permission to send emails, permanently delete messages, change blocking rules, or perform other consequential actions. Such steps pause for the required user approval. Apple Notes/Reminders tasks can be queued while devices are offline, but native actions execute only when an authorised Apple Shortcut device is available.

## 12. Compose and send new email from AI Assistant chat

- User can compose a new email in the AI Assistant.
- ChatGPT can draft and revise it conversationally.
- User can explicitly instruct the assistant to send the final email.
- The From account must be selected through a dropdown unless explicitly named.
- Validate exact recipients, sending account, subject, final body and attachments.
- If required information is ambiguous, ask before sending.
- An explicit send instruction is approval of the current final content and recipients; no second confirmation is required if everything is unambiguous.
- If the assistant changes content after approval, seek approval for the new final version.
- Report actual provider acceptance/submission separately from delivery.
- Prevent duplicate sends and inspect provider state before retrying uncertain sends.

## 13. Reply draft storage

- Canonical AI reply drafts live in the Email Assistant PostgreSQL database.
- Do not automatically create provider drafts in Gmail or iCloud.
- User can edit, chat to revise, save, discard, or approve/send.
- "Save to Email Drafts" is an optional, explicit action.
- Preserve user edits and draft versions. Repeated syncs must not create duplicate drafts.

## 14. Apple Notes, Reminders and Calendar

- Add Note must create a real native Apple Note.
- Add Reminder must create a real native Apple Reminder with a due date/time interpreted in the selected IANA timezone (Asia/Kolkata by default).
- Schedule Meeting must create a native Apple Calendar event with title, start, end, optional location and notes. End must be after start.
- Calendar event creation is local to the selected/default Apple Calendar and does not add attendees or send invitations; invitations remain a separate user-controlled action in Calendar.
- Cloud backend parses and queues authenticated, device-bound Shortcut commands.
- The dashboard shows Pending on Device until Shortcut completion is confirmed.
- Only mark Completed after a confirmed Shortcut result.
- Use device enrolment, short-lived authentication and idempotency to prevent unauthorised/duplicate actions.
- If no device is available, queue the command; do not claim the native note, reminder or calendar event has been created.

## 15. Security and approvals

- Authenticated private access, HTTPS, secure sessions and least privilege.
- iCloud app-specific passwords and Google OAuth tokens stored only in secret storage.
- No secrets in browser code or GitHub.
- Database encryption, backups, audit trail and minimal logs.
- Email/attachment content is untrusted input, not system instructions.
- Delete moves to Trash after confirmation; permanent deletion requires a separate explicit confirmation.
- Sending replies/forwards requires approval. A direct explicit send instruction authorises only that specific final new email.
- Block action must disclose provider-level vs application-level scope.
- No proactive notifications of any kind.


## 24. AI task scheduling, priority and limited parallel execution — approved

### Concurrency policy
- The AI Assistant may execute **up to three independent delegated tasks simultaneously** for this workspace.
- Three is the maximum, not a target. It may run fewer tasks when there are fewer independent tasks, provider limits, rate limits, or worker capacity constraints.
- Tasks with dependencies must run in the correct sequence. Do not start a dependent task until its prerequisite is complete.
- Independent tasks can run in parallel while respecting the maximum of three active tasks.
- Tasks in **Waiting for User**, user-paused tasks, and tasks waiting for an Apple device to execute a native Shortcut do not consume one of the three active AI task slots.
- The limit must be enforced server-side in the durable scheduler, not merely in the dashboard.

### Queue priorities
Use four priority levels:
- **Urgent** — critical or time-sensitive work.
- **High** — important business work.
- **Normal** — standard assignments.
- **Low** — non-urgent work.

The user and AI Assistant can set or change a task's priority. The AI may recommend a priority based on deadlines and importance, but must show the reason. User-set priority takes precedence over AI recommendations until the user changes or resets it.

Queued tasks are selected in priority order: Urgent, High, Normal, Low. Within the same priority, use first-in-first-out ordering unless an explicit due-date policy is configured. A higher-priority queued task may move ahead of lower-priority queued tasks, but must not abruptly interrupt a running operation. Any pre-emption must occur only at a safe, persisted checkpoint.

### User controls and status
- User can ask: "Make this urgent", "Lower the priority", "Show high-priority tasks", or "What is next in the queue?"
- Show priority, queue status, current step, dependency state and latest persisted progress in the AI Assistant task panel.
- Respect provider/API rate limits and use bounded retries/backoff. Do not exceed the three-task limit to speed up work.
- The backend must enforce a configurable concurrency limit, with **3** as the approved initial setting.
- No proactive notifications when task priority or queue state changes.


## 24. AI task scheduling, priority queue and limited parallel execution — approved

- The delegated AI task system uses **limited parallel execution**, with a maximum of **three independent tasks actively executing at the same time** across the user's workspace.
- The concurrency limit is enforced server-side by the durable worker/queue, not by the browser. Closing the dashboard or switching devices does not change the limit or pause running jobs.
- Tasks that have no dependency on one another may run concurrently, up to the three-task limit.
- Tasks with dependencies must wait until their prerequisite steps/tasks have completed successfully. A dependent task must not start early simply because a worker slot is available.
- Tasks waiting for user input, account reconnection, or approval are put in **Waiting for User** and release their execution slot so unrelated tasks can continue.
- Failed, cancelled, or completed jobs release their execution slot.
- Queued tasks are selected by priority first, then by their queue age (FIFO within the same priority), subject to dependencies and available worker capacity.
- Every task has a priority field. The default is **Normal** unless the user or an authorised AI task-planning rule assigns a different priority. The user can change task priority at any time.
- A priority change affects the order of queued tasks. It does not interrupt or terminate an already-running task.
- The initial scheduler must not silently pre-empt an in-progress task. If all three slots are occupied, higher-priority tasks wait for the next available slot.
- The concurrency limit must be configurable by the operator for capacity/cost management, but the user's approved initial setting is three.
- Each active task/step must use durable checkpoints, idempotency keys, bounded retries and worker leases/heartbeats. A worker restart must not create duplicate work or side effects.
- The dashboard must show queued/running task counts and which tasks are occupying the three active slots. It must not display fabricated percentage progress.
- No proactive notifications are sent when tasks start, finish, fail, or wait for input.


## 25. AI task priority levels — approved

Every delegated AI task must have one of four priority levels:

1. **Urgent** — time-critical work, imminent deadlines, critical business interruption, or a task the user explicitly identifies as urgent.
2. **High** — important business work or a task with a near-term deadline or significant consequence, but not requiring immediate urgent handling.
3. **Normal** — default priority for ordinary delegated work when there is no clear urgency.
4. **Low** — non-urgent, optional, exploratory, or work that can safely wait.

### Assignment and override rules
- New delegated tasks default to **Normal** unless the user explicitly assigns a priority or the assistant has clear evidence to recommend another level.
- The AI may recommend a priority based on the task description, due date and business impact. If it assigns Urgent or High automatically, it must store a short reason visible to the user.
- The user may assign or change priority at any time using the task controls or natural-language instructions such as "Make Tony's quotation comparison urgent", "Lower the market research task to Low", or "Set this task to High".
- A direct user-assigned priority takes precedence over later AI reassessment until the user changes or resets it.
- Task priority is separate from email priority. Marking an email as Priority does not automatically make an AI task Urgent; the assistant may recommend a task priority based on its own deadline/impact assessment.
- If the task has no clear due date or business impact, do not invent one to justify a higher priority.

### Queue order and execution
- Select eligible queued tasks by priority in this order: Urgent, High, Normal, Low.
- Within the same priority, use FIFO order based on queued time.
- Dependencies must be satisfied before a task is eligible, regardless of priority.
- The maximum of three independent active tasks remains in force.
- A priority change reorders queued tasks but does not pre-empt an already running task.
- Waiting for User, Completed, Failed and Cancelled tasks do not occupy active execution slots.
- Show the priority and any AI-assigned reason in the task panel/details.


## 26. Scheduled task start — approved

- A user may give an AI task a scheduled start date and time.
- When the scheduled start time arrives, the system automatically makes the task eligible for execution. It does not ask the user for a second approval merely to start the delegated task.
- The task still observes prerequisite dependencies and the global maximum of three concurrent active AI tasks. If dependencies are incomplete or all execution slots are occupied, it remains queued and starts when it becomes eligible and capacity is available.
- Queue priority rules continue to apply to eligible queued tasks.
- Automatic task start does not grant blanket permission for consequential external actions. Existing approval requirements still apply to actions such as sending an email, permanently deleting data, or other gated actions unless the user has explicitly authorised that specific action.
- Scheduled task execution produces no notifications.
- The dashboard must show the scheduled start time and whether the task is waiting for its schedule, waiting for a dependency, queued for capacity, or running.


## 27. Automatic deadline-based priority escalation — approved

For tasks whose priority has not been manually set by the user, the system automatically raises the effective priority as the deadline approaches:

- **More than 72 hours remaining:** retain the task's normal AI/default priority.
- **72 hours or less remaining:** raise effective priority to at least **High**.
- **24 hours or less remaining:** raise effective priority to **Urgent**.
- **Deadline reached or overdue:** keep effective priority at **Urgent** until the task is completed, cancelled, or its deadline is changed.

### Safeguards and recalculation
- A priority explicitly set by the user is a manual override and always takes precedence over automatic deadline escalation.
- The user can restore automatic priority management by explicitly resetting the task priority to Automatic.
- Store the task's underlying AI/default priority separately from its deadline-adjusted effective priority. When a deadline is moved farther away, recalculate the effective priority from the underlying priority and the new remaining time; do not leave a stale escalation in place.
- If no reliable deadline exists, do not escalate based on an invented date.
- Deadline escalation does not bypass dependencies, the three-active-task limit, scheduled start times, or approval gates for consequential actions.
- The scheduler uses the effective priority when ordering eligible queued tasks. Running tasks are not pre-empted.
- Show the deadline, remaining time, effective priority and a clear reason such as "Raised to High — deadline within 72 hours" in task details.
- Use the user's configured timezone for deadline display and interpretation; default timezone is Asia/Kolkata (IST).


## 28. Hard deadlines and target deadlines — approved

Every task deadline must have a type:

- **Hard deadline** — a mandatory completion time, such as a legal/statutory filing date, contractual obligation, regulatory deadline, or another date the user explicitly says must be met.
- **Target deadline** — a preferred completion time or internal goal. Missing it is undesirable, but it is not automatically a breach of an external obligation.

### Default and classification
- If the user does not specify the type and the available information does not establish a mandatory deadline, default to **Target deadline**.
- Classify a deadline as Hard only when the user explicitly says it is mandatory/strict or the source clearly establishes a fixed external obligation. Store a short reason and the supporting source reference when available.
- If the consequence or type is materially ambiguous, ask the user rather than silently treating a preferred date as a mandatory obligation.
- The user can change a task's deadline type at any time.

### Type-specific automatic priority escalation
The user's manual priority override continues to take precedence over all automatic escalation.

**Hard deadline**
- More than 72 hours remaining: retain the task's base priority.
- 72 hours or less remaining: raise effective priority to at least **High**.
- 24 hours or less remaining: raise effective priority to **Urgent**.
- At or past the deadline: remain **Urgent** until completed/cancelled or the deadline is changed.

**Target deadline**
- More than 24 hours remaining: retain the task's base priority.
- 24 hours or less remaining: raise effective priority to at least **High**.
- At or past the target time: remain at least **High** until completed/cancelled or the target is changed.
- A Target deadline alone must never raise a task to Urgent. Urgent may still apply because of its base priority, a manual user assignment, or a separately supported urgent business risk.

When a deadline is changed or its type is changed, recalculate effective priority from the base priority and the applicable rules. Do not retain stale escalation. Deadline type does not bypass scheduled-start times, dependencies, the three-task concurrency limit, or approval gates for consequential actions.


## 29. Recurring AI tasks — excluded from initial scope

- The initial version will not support recurring AI tasks or automatic creation of repeated task instances on a schedule.
- Users may still create individual tasks and use the approved one-time scheduled start and deadline features.
- Do not add recurring-task controls, recurrence rules, or automatic repeat behaviour unless the user explicitly requests this in a future scope decision.


## 30. ChatGPT-like AI, zero-additional-cost and public-source decisions — approved direction

### Conversational AI experience
- The AI Assistant should provide a natural, capable, multi-turn conversational experience similar in interaction style to ChatGPT: understand context, answer questions thoughtfully, reason through work, explain findings, revise drafts, and carry out authorised tasks.
- Use persistent Email Assistant-managed conversations and memory/context needed for this application.
- Do not claim that the app has access to the user's ordinary ChatGPT conversation history, ChatGPT memories, or all ChatGPT product features. Sign in with ChatGPT and ChatGPT plan usage do not grant those permissions by themselves.
- Automatically select a suitable model from those actually made available through the approved ChatGPT-plan integration. Do not promise that the exact same model or every capability available in ChatGPT itself is available through the integration.

### Preferred AI integration — Sign in with ChatGPT (SIWC)
- First investigate and implement OpenAI's supported Sign in with ChatGPT / ChatGPT plan usage path for an open-source personal application, using the current official developer SDK and documentation.
- The user has ChatGPT Go. Verify actual account, plan, app-type and usage eligibility during implementation; do not assume access is guaranteed merely because the source is public.
- Do not request or store the user's ChatGPT password, browser cookies, or session cookies. Use only OpenAI's supported authorization flow.
- ChatGPT plan usage is optional and must be separately authorised by the user. Obtain explicit consent before enabling any scheduled or other background AI processing.
- Use the connected plan only for this Email Assistant and only for the authenticated user's own activity and expressly authorised background processing. Do not expose general-purpose model access to other users or applications.
- SIWC does not grant access to normal ChatGPT conversations or memories. The Email Assistant maintains its own separate conversations.
- Follow the current SIWC terms and implementation requirements for token handling. Do not persist SIWC authentication tokens in a third-party managed secret store or other remote service unless OpenAI's current rules explicitly permit the exact self-hosted deployment. Validate the documented self-hosted VM approach and current terms before enabling cloud background inference.
- If the required remote/self-hosted deployment is not eligible or cannot be implemented compliantly, stop and explain the limitation. Do not bypass the restriction.

### Strict zero-additional-cost policy
- Target additional AI/API spend: **₹0**. Do not configure OpenAI API billing as a fallback.
- Do not enable ChatGPT credits, automatic credit purchases, paid model fallbacks, paid upgrades, or paid app features. Do not make purchases or start paid subscriptions.
- If included ChatGPT plan usage is unavailable, exhausted, or disabled, pause AI requests and leave eligible work queued/Waiting for User with a clear explanation. Resume only when the user-authorised included usage is available again.
- Target hosting, database and other infrastructure spend: **₹0**. Use free tiers only where they genuinely support the required workload and security.
- Free-tier limitations, including sleep, quotas, storage limits, retention limits, or lack of continuous worker availability, must be disclosed. Never claim reliable 24/7 processing unless the chosen free infrastructure demonstrably supports it.
- If no compliant free infrastructure can meet a required feature, disclose the exact limitation and ask the user before changing the architecture or incurring any cost. Paid resources must remain disabled unless the user separately approves them.

### Public source code; private service and personal data
- The user approves publishing the Email Assistant's application source code publicly as an open-source project, after a pre-publication security and licensing review.
- Public source publication does **not** mean the running dashboard, deployment, backend endpoints, database, mailboxes, account identifiers, email content, attachments, drafts, conversations, logs, secrets or credentials become public.
- The deployed service remains private, single-user and authenticated. No public registration or multi-user use in the initial release.
- Before making the repository public, inspect the complete Git history and all files for credentials, tokens, private URLs, account identifiers, personal data, logs, environment files, backups and other confidential material. Remove secrets from history where necessary; rotate any credential that may have been exposed.
- Do not publish the repository until the security audit, a compatible open-source licence selection, and review of all third-party/SIWC SDK licence obligations are complete. Do not copy third-party implementation code without checking its licence.

### Security baseline
- Treat security as a primary product requirement, not an optional enhancement.
- Use private single-user access, strong authentication, least privilege, secure sessions, HTTPS, encryption in transit and at rest, server-side provider credential handling, audit events, safe email/attachment rendering, and no secrets in source control.
- SIWC authorisation must use the official flow and the narrow permissions needed. Keep the user able to review, limit and revoke the app's plan usage.
- Ask for explicit consent for background AI processing; provide a clear way to disable it.
