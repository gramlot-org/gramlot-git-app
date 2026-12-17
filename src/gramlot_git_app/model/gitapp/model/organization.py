class Table:
    def config_db(self, pkg):
        tbl = pkg.table(
            "organization",
            pkey="id",
            name_long="Organization",
            name_plural="Organizations",
            caption_field="login",
        )
        tbl.options().sysFields()
        tbl.column(
            "git_host_id", size="22", group="_", name_long="Git Host", notnull=True
        ).relation("git_host.id", relation_name="organizations", foreign_key=True, onDelete="raise")
        tbl.column("github_id", dtype="L", name_long="GitHub ID", indexed=True)
        tbl.compositeColumn("host_github_id", columns="git_host_id,github_id", unique=True)
        tbl.column("login", name_long="Login name", notnull=True)
        tbl.compositeColumn("host_login", columns="git_host_id,login", unique=True)
        tbl.aliasColumn("forge_type", "@git_host_id.type", name_long="Forge Type")
        tbl.column("name", name_long="Name")
        tbl.column("org_user_id", size="22", group="_", name_long="Org User").relation(
            "gh_user.id", relation_name="organizations", foreign_key=True, onDelete="setnull"
        )
        tbl.column("html_url", name_long="URL")
        tbl.column("avatar_url", name_long="Avatar URL")
        tbl.column("github_created_at", dtype="DHZ", name_long="GitHub Created")
        tbl.column("github_updated_at", dtype="DHZ", name_long="GitHub Updated")
        tbl.column("raw", dtype="X", name_long="Raw Payload")
        tbl.column("commit_policy", name_long="Commit Policy")
        tbl.column("inactive", dtype="B", indexed=True, name_long="Inactive")
        tbl.formulaColumn(
            "num_repositories",
            select={
                "table": "gitapp.repository",
                "columns": "COUNT(*)",
                "where": "$organization_id=#THIS.id",
            },
            dtype="L",
            name_long="Num repositories",
        )
