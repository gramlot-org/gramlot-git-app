class Table:
    def config_db(self, pkg):
        tbl = pkg.table(
            "branch", pkey="id", name_long="Branch", name_plural="Branches", caption_field="name"
        )
        tbl.options().sysFields()
        tbl.column("repository_id", size="22", group="_", name_long="Repository").relation(
            "repository.id", relation_name="branches", foreign_key=True, onDelete="cascade"
        )
        tbl.column("name", name_long="Name", notnull=True)
        tbl.column("commit_sha", name_long="Commit SHA")
        tbl.column("protected", dtype="B", name_long="Protected")
        tbl.column("is_default", dtype="B", name_long="Default Branch")
        tbl.column("commit_policy", name_long="Commit Policy")
        tbl.column("last_sync_ts", dtype="DHZ", name_long="Last Sync")
        tbl.column("pushed_at", dtype="DHZ", name_long="Last Push")
        tbl.compositeColumn("repo_branch", columns="repository_id,name", unique=True)
        tbl.aliasColumn(
            "organization_name", "@repository_id.@organization_id.login", name_long="Organization"
        )
        tbl.aliasColumn("repo_name", "@repository_id.name", name_long="Repository Name")
        tbl.aliasColumn("repo_full_name", "@repository_id.full_name", name_long="Repository")
        tbl.aliasColumn("repo_group", "@repository_id.repo_group", name_long="Group")
        tbl.formulaColumn(
            "last_commit_ts",
            select={
                "table": "gitapp.branch_commit",
                "columns": "MAX(@commit_id.author_date)",
                "where": "$branch_id=#THIS.id",
            },
            dtype="DHZ",
            name_long="Last Commit",
        )
        tbl.formulaColumn(
            "commit_count",
            select={
                "table": "gitapp.branch_commit",
                "columns": "COUNT($id)",
                "where": "$branch_id=#THIS.id",
            },
            dtype="L",
            name_long="Commits",
        )
