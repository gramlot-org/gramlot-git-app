class Table:
    def config_db(self, pkg):
        tbl = pkg.table(
            "commit", pkey="id", name_long="Commit", name_plural="Commits", caption_field="sha"
        )
        tbl.options().sysFields()
        tbl.column("repository_id", size="22", group="_", name_long="Repository").relation(
            "repository.id", relation_name="commits", foreign_key=True, onDelete="cascade"
        )
        tbl.column("sha", name_long="SHA", notnull=True, indexed=True)
        tbl.column("author_name", name_long="Author Name")
        tbl.column("author_email", name_long="Author Email", indexed=True)
        tbl.column("author_date", dtype="DHZ", name_long="Author Date", indexed=True)
        tbl.column("message", dtype="T", name_long="Message")
        tbl.column("files_changed", dtype="I", name_long="Files Changed")
        tbl.index("repository_id,sha", unique=True)
        tbl.aliasColumn(
            "organization_name", "@repository_id.@organization_id.login", name_long="Organization"
        )
        tbl.aliasColumn("repo_full_name", "@repository_id.full_name", name_long="Repository")
        tbl.aliasColumn("repo_group", "@repository_id.repo_group", name_long="Group")
        tbl.formulaColumn(
            "branch_names",
            select={
                "table": "gitapp.branch_commit",
                "columns": "STRING_AGG(@branch_id.name, ', ')",
                "where": "$commit_id=#THIS.id",
            },
            name_long="Branches",
        )
