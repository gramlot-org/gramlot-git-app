class Table:
    def config_db(self, pkg):
        tbl = pkg.table(
            "issue", pkey="id", name_long="Issue", name_plural="Issues", caption_field="title"
        )
        tbl.options().sysFields()
        tbl.column("git_host_id", size="22", group="_", name_long="Git Host").relation(
            "git_host.id", relation_name="issues", foreign_key=True, onDelete="raise"
        )
        tbl.column("github_id", dtype="L", indexed=True, name_long="GitHub ID")
        tbl.compositeColumn("host_github_id", columns="git_host_id,github_id", unique=True)
        tbl.column("repository_id", size="22", group="_", name_long="Repository").relation(
            "repository.id", relation_name="issues", foreign_key=True, onDelete="cascade"
        )
        tbl.column("author_id", size="22", group="_", name_long="Author").relation(
            "gh_user.id", relation_name="authored_issues", foreign_key=True, onDelete="setnull"
        )
        tbl.column("number", dtype="L", indexed=True, name_long="Number")
        tbl.column("title", name_long="Title")
        tbl.column("body", name_long="Body")
        tbl.column(
            "state",
            size=":16",
            indexed=True,
            name_long="State",
            comment="Choices: open:Open,closed:Closed",
        )
        tbl.column("state_reason", size=":32", name_long="State Reason")
        tbl.column("html_url", name_long="URL")
        tbl.column("github_created_at", dtype="DHZ", indexed=True, name_long="GitHub Created")
        tbl.column("github_updated_at", dtype="DHZ", indexed=True, name_long="GitHub Updated")
        tbl.column("github_closed_at", dtype="DHZ", name_long="GitHub Closed")
        tbl.column("metadata", dtype="X", name_long="Metadata")
        tbl.aliasColumn(
            "organization_name", "@repository_id.@organization_id.login", name_long="Organization"
        )
        tbl.aliasColumn("repo_group", "@repository_id.repo_group", name_long="Group")
        tbl.compositeColumn("repo_number_id", columns="repository_id,number", unique=True)
        tbl.bagItemColumn(
            "labels_json", bagcolumn="$metadata", itempath="labels", name_long="Labels"
        )
        tbl.bagItemColumn(
            "milestone_title",
            bagcolumn="$metadata",
            itempath="milestone.title",
            name_long="Milestone",
        )
        tbl.bagItemColumn(
            "comments_count", bagcolumn="$metadata", itempath="comments", name_long="Comments"
        )
        tbl.formulaColumn(
            "is_user_connected",
            exists={
                "table": "gitapp.gh_user_connection",
                "where": "$issue_id=#THIS.id AND @gh_user_id.adm_user_id=:env_user_id",
            },
            dtype="B",
            name_long="Connected",
        )
        tbl.formulaColumn(
            "is_user_author", "@author_id.adm_user_id=:env_user_id", dtype="B", name_long="Author"
        )
        tbl.formulaColumn(
            "cnt_user",
            "CASE WHEN $is_user_connected IS TRUE THEN 1 ELSE 0 END",
            dtype="L",
            name_long="Mine Cnt.",
        )
