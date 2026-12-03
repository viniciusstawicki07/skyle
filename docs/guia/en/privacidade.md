# Privacy and security

English · [Português (Brasil)](../privacidade.md)

## Local only

Skyle runs on your machine without accounts, telemetry or a central cloud service. Native installations listen on `127.0.0.1`. Docker listens internally on all interfaces but publishes the port on loopback only. Keep the Compose port restriction.

The API, MCP and presence hooks require the generated token; `/health` is public. Browser authentication is stored locally. Rotate the token in Settings if needed; update agent environment variables and restart clients afterward.

## What is collected

Usage sources are optional and mounted read-only. Skyle retains numbers and metadata: agent, model, times, token types, working folder, tool/executable names and file basenames. Project/card assignment is based on working directories and observed activity intervals. Presence is temporary; session identifiers are hashed in memory.

Conversation prompts, replies, command arguments, command output and file contents from agent transcripts are never retained or returned by usage APIs. Tool metadata and token statistics do not reconstruct a conversation.

## Git tokens and project files

Optional GitHub/GitLab tokens support read-only provider queries for repository-only projects. Use minimal read permissions. Saved tokens are not shown again. Local projects use local git; the application never commits, pushes or tags.

Project setup writes only approved files under the configured root. Removing a project/component registration does not delete its repository. Generated instruction templates and optional ai-memory integration can be selected independently.

## Hooks, demo and backups

Presence hooks validate the agent and token, send only to loopback and treat stdin as bytes, never shell code. See [hooks](hooks.md). Extra registered MCP agents have no inferred presence or usage collection.

Demo mode uses fictional in-browser data and does not change your installation. Backup packages include the database and bug screenshots. Secrets are excluded by default; encryption can include them. Unencrypted packages containing secrets require care. See [backup](backup.md).

Bug screenshots are user-provided attachments and may contain sensitive information: review them before attaching or sharing a backup. Keep real user paths, names, organizations and projects out of source, fixtures, examples and published artifacts. Old private history is handled separately during public-release preparation.
