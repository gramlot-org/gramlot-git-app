class Table:
    def config_db(self, pkg):
        tbl = pkg.table(
            "repository",
            pkey="id",
            name_long="Repository",
            name_plural="Repositories",
            caption_field="name",
        )
        tbl.options().sysFields()
        tbl.column("git_host_id", size="22", group="_", name_long="Git Host").relation(
            "git_host.id", relation_name="repositories", foreign_key=True, onDelete="raise"
        )
        tbl.column("github_id", dtype="L", indexed=True, name_long="GitHub ID")
        tbl.compositeColumn("host_github_id", columns="git_host_id,github_id", unique=True)
        tbl.column("name", name_long="Name")
        tbl.column("full_name", indexed=True, name_long="Full Name")
        tbl.compositeColumn("host_full_name", columns="git_host_id,full_name", unique=True)
        tbl.column("private", dtype="B", indexed=True, name_long="Private")
        tbl.column("archived", dtype="B", indexed=True, name_long="Archived")
        tbl.column("organization_id", size="22", group="_", name_long="Organization").relation(
            "organization.id", relation_name="repositories", foreign_key=True, onDelete="cascade"
        )
        tbl.column("description", name_long="Description", name_short="Descr.")
        tbl.column("default_branch", name_long="Default Branch")
        tbl.column("html_url", name_long="URL")
        tbl.column("metadata", dtype="X", name_long="Metadata")
        tbl.column("webhook_sync", dtype="B", indexed=True, name_long="Webhook Sync")
        tbl.column("repo_group", size=":32", name_long="Repository Group").relation(
            "repo_group.code", relation_name="repositories", foreign_key=True, onDelete="setnull"
        )
        tbl.column("inactive", dtype="B", indexed=True, name_long="Inactive")
        tbl.column("closure_date", dtype="D", name_long="Closure Date")
        tbl.column("closure_reason", name_long="Closure Reason")
        tbl.column("internal_notes", name_long="Internal Notes")
        tbl.column("commit_policy", name_long="Commit Policy")
        tbl.column("last_sync_ts", dtype="DHZ", name_long="Last Sync")
        tbl.column("clone_path", name_long="Clone Path")
        tbl.column("local_head_sha", name_long="Local HEAD SHA")
        tbl.column("local_branch", name_long="Local Branch")
        tbl.column("last_pull_ts", dtype="DHZ", name_long="Last Pull")
        tbl.bagItemColumn(
            "avatar_url", bagcolumn="$metadata", itempath="owner.avatar_url", name_long="Avatar URL"
        )
        tbl.bagItemColumn(
            "github_created_at",
            bagcolumn="$metadata",
            itempath="created_at",
            name_long="GitHub Created",
        )
        tbl.bagItemColumn(
            "github_updated_at",
            bagcolumn="$metadata",
            itempath="updated_at",
            name_long="GitHub Updated",
        )
        tbl.column("pushed_at", dtype="DHZ", name_long="Last Push")
        tbl.formulaColumn(
            "open_issues_count",
            select={
                "table": "gitapp.issue",
                "columns": "COUNT(*)",
                "where": "$repository_id=#THIS.id AND $state='open'",
            },
            dtype="L",
            name_long="Open Issues",
        )
        tbl.formulaColumn(
            "open_pull_requests_count",
            select={
                "table": "gitapp.pull_request",
                "columns": "COUNT(*)",
                "where": "$repository_id=#THIS.id AND $state='open'",
            },
            dtype="L",
            name_long="Open PRs",
        )
        tbl.formulaColumn(
            "is_user_connected",
            exists={
                "table": "gitapp.gh_user_connection",
                "where": "$repository_id=#THIS.id AND @gh_user_id.adm_user_id=:env_user_id",
            },
            dtype="B",
            name_long="Connected",
        )
        tbl.formulaColumn(
            "has_user_open_issues",
            exists={
                "table": "gitapp.issue",
                "where": "$repository_id=#THIS.id AND $state='open' AND @author_id.adm_user_id=:env_user_id",
            },
            dtype="B",
            name_long="Has My Issues",
        )
        tbl.formulaColumn(
            "has_user_assigned_issues",
            exists={
                "table": "gitapp.gh_user_connection",
                "where": "@issue_id.repository_id=#THIS.id AND @issue_id.state='open' AND @gh_user_id.adm_user_id=:env_user_id",
            },
            dtype="B",
            name_long="Has Assigned Issues",
        )
        tbl.formulaColumn(
            "has_user_open_prs",
            exists={
                "table": "gitapp.pull_request",
                "where": "$repository_id=#THIS.id AND $state='open' AND @author_id.adm_user_id=:env_user_id",
            },
            dtype="B",
            name_long="Has My PRs",
        )
        tbl.formulaColumn(
            "has_user_assigned_prs",
            exists={
                "table": "gitapp.gh_user_connection",
                "where": "@pull_request_id.repository_id=#THIS.id AND @pull_request_id.state='open' AND @gh_user_id.adm_user_id=:env_user_id",
            },
            dtype="B",
            name_long="Has Assigned PRs",
        )
        tbl.formulaColumn(
            "needs_attention",
            "$has_user_open_issues OR $has_user_assigned_issues OR $has_user_open_prs OR $has_user_assigned_prs",
            dtype="B",
            name_long="Needs Attention",
        )
        tbl.formulaColumn(
            "has_pending_events",
            exists={
                "table": "gitapp.webhook_event",
                "where": "$repo_id=#THIS.id AND $received_at > #THIS.last_sync_ts",
            },
            dtype="B",
            name_long="Pending Events",
        )
        tbl.formulaColumn(
            "sync_status",
            "CASE\n                WHEN $last_sync_ts IS NULL THEN NULL\n                WHEN $needs_sync THEN FALSE\n                ELSE TRUE\n            END",
            dtype="B",
            name_long="Sync Status",
        )
        tbl.formulaColumn(
            "branch_count",
            select={
                "table": "gitapp.branch",
                "columns": "COUNT(*)",
                "where": "$repository_id=#THIS.id",
            },
            dtype="L",
            name_long="Branches",
        )
        tbl.formulaColumn(
            "last_commit_ts",
            select={
                "table": "gitapp.commit",
                "columns": "MAX($author_date)",
                "where": "$repository_id=#THIS.id",
            },
            dtype="DHZ",
            name_long="Last Commit",
        )
        tbl.formulaColumn(
            "clone_status",
            "CASE\n                WHEN $clone_path IS NULL OR $clone_path = '' THEN NULL\n                WHEN $last_pull_ts IS NULL THEN FALSE\n                WHEN $pushed_at > $last_pull_ts THEN FALSE\n                ELSE TRUE\n            END",
            dtype="B",
            name_long="Clone Status",
        )
        tbl.formulaColumn(
            "needs_sync",
            "CASE\n                WHEN $last_sync_ts IS NULL THEN TRUE\n                WHEN $pushed_at > $last_sync_ts THEN TRUE\n                ELSE FALSE\n            END",
            dtype="B",
            name_long="Needs Sync",
        )
