# Git App

## Explore an organization

Select atlante in the sidebar to see its four repositories. Expand the arrow next to atlante and choose gateway. Select Branch, Pull request, Issue or Commit to inspect related records. Choose the organization name above the repository to return. Tutte le tabelle opens the complete local catalog.

## Connect without a webhook

Choose Collega organizzazione, enter gramlot-org and click Collega. Select gramlot to see its branches. GitHub supplies public data without credentials. For Forgejo choose the provider and enter the HTTPS server URL, including any installation subdirectory. Each repository section reads the first 100 API results at most. Issue excludes pull requests from that result. Aggiorna fetches the organization and current section again. Requests are subject to GitHub rate limits. To disconnect, choose Cambia organizzazione and Torna alla demo.

## Provider tokens

In the installed Mac application select the provider, enter the server for Forgejo, and choose Salva nel Portachiavi. Check the URL in the native dialog and supply a read-only token. Stato token checks local storage, not authorization at the provider. Rimuovi token asks for confirmation. Each API base has its own Keychain item. Git App does not use or change the global GramlotX account. Web previews cannot access tokens. The first page contains up to 100 records on GitHub and up to 50 on Forgejo.

## Optional 1Password CLI

Enable the 1Password desktop app integration with its CLI. Select GitHub or specify your Forgejo server, choose Usa 1Password and check the destination URL in the Mac dialog. Paste a field reference such as op://Development/GitHub/token. A section before the field is optional. Do not paste the token itself. Git App keeps the reference in a separate Keychain entry. Stato token checks configuration without reading the secret.

Collega and Aggiorna use op read on demand for each API request. Approve access in 1Password when requested. A failed read blocks that request. Scollega 1Password removes only the reference and resumes any previous local token. The app does not edit your 1Password vault.

## Review local events

In the demo, open Eventi webhook and select demo-gateway. Its links lead to the corresponding repository and issue. No webhook receiver runs in this version.

## Local data

This desktop app initializes its own GramlotX database with synthetic data once. The browser has no write commands. API results remain in memory and never replace the local records.

## Chat

Use the speech bubble at the far right to open or hide the chat. Type /aiuto for local help. In the installed app, choose a model configured in GramlotX before sending a question. The app includes up to five recent exchanges with the same model. It does not attach repository data or credentials. Keep secrets out of messages. Nuova chat clears the conversation.
