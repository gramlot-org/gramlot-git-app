class Table:
    def config_db(self, pkg):
        tbl = pkg.table(
            "issue_comment",
            pkey="id",
            name_long="Issue Comment",
            name_plural="Issue Comments",
            caption_field="body_preview",
        )
        tbl.options().sysFields()
        tbl.column("git_host_id", size="22", group="_", name_long="Git Host").relation(
            "git_host.id", relation_name="issue_comments", foreign_key=True, onDelete="raise"
        )
        tbl.column("github_id", dtype="L", indexed=True, name_long="GitHub ID")
        tbl.compositeColumn("host_github_id", columns="git_host_id,github_id", unique=True)
        tbl.column("issue_id", size="22", group="_", name_long="Issue").relation(
            "issue.id", relation_name="comments", foreign_key=True, onDelete="cascade"
        )
        tbl.column("author_id", size="22", group="_", name_long="Author").relation(
            "gh_user.id", relation_name="issue_comments", foreign_key=True, onDelete="setnull"
        )
        tbl.column("body", name_long="Body")
        tbl.column("html_url", name_long="URL")
        tbl.column("github_created_at", dtype="DHZ", indexed=True, name_long="Created")
        tbl.column("github_updated_at", dtype="DHZ", name_long="Updated")
        tbl.column("metadata", dtype="X", name_long="Metadata")
        tbl.aliasColumn(
            "organization_name",
            "@issue_id.@repository_id.@organization_id.login",
            name_long="Organization",
        )
        tbl.aliasColumn("repo_group", "@issue_id.@repository_id.repo_group", name_long="Group")
        tbl.formulaColumn("body_preview", "SUBSTRING($body, 1, 100)", name_long="Preview")
