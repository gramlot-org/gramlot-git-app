class Table:
    def config_db(self, pkg):
        tbl = pkg.table(
            "pull_request",
            pkey="id",
            name_long="Pull Request",
            name_plural="Pull Requests",
            caption_field="title",
        )
        tbl.options().sysFields()
        tbl.column("git_host_id", size="22", group="_", name_long="Git Host").relation(
            "git_host.id", relation_name="pull_requests", foreign_key=True, onDelete="raise"
        )
        tbl.column("github_id", dtype="L", indexed=True, name_long="GitHub ID")
        tbl.compositeColumn("host_github_id", columns="git_host_id,github_id", unique=True)
        tbl.column("repository_id", size="22", group="_", name_long="Repository").relation(
            "repository.id", relation_name="pull_requests", foreign_key=True, onDelete="cascade"
        )
        tbl.column("author_id", size="22", group="_", name_long="Author").relation(
            "gh_user.id",
            relation_name="authored_pull_requests",
            foreign_key=True,
            onDelete="setnull",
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
        tbl.column("html_url", name_long="URL")
        tbl.column("draft", dtype="B", indexed=True, name_long="Draft")
        tbl.column("merged", dtype="B", indexed=True, name_long="Merged")
        tbl.column("mergeable", dtype="B", name_long="Mergeable")
        tbl.column("mergeable_state", size=":32", name_long="Mergeable State")
        tbl.column("head_ref", name_long="Head Branch")
        tbl.column("head_sha", size=":40", name_long="Head SHA")
        tbl.column("base_ref", name_long="Base Branch")
        tbl.column("base_sha", size=":40", name_long="Base SHA")
        tbl.column("merge_commit_sha", size=":40", name_long="Merge Commit SHA")
        tbl.column("github_created_at", dtype="DHZ", indexed=True, name_long="GitHub Created")
        tbl.column("github_updated_at", dtype="DHZ", indexed=True, name_long="GitHub Updated")
        tbl.column("github_closed_at", dtype="DHZ", name_long="GitHub Closed")
        tbl.column("github_merged_at", dtype="DHZ", indexed=True, name_long="GitHub Merged")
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
        tbl.bagItemColumn(
            "review_comments_count",
            bagcolumn="$metadata",
            itempath="review_comments",
            name_long="Review Comments",
        )
        tbl.bagItemColumn(
            "commits_count", bagcolumn="$metadata", itempath="commits", name_long="Commits"
        )
        tbl.bagItemColumn(
            "additions", bagcolumn="$metadata", itempath="additions", name_long="Additions"
        )
        tbl.bagItemColumn(
            "deletions", bagcolumn="$metadata", itempath="deletions", name_long="Deletions"
        )
        tbl.bagItemColumn(
            "changed_files",
            bagcolumn="$metadata",
            itempath="changed_files",
            name_long="Changed Files",
        )
        tbl.formulaColumn(
            "is_user_connected",
            exists={
                "table": "gitapp.gh_user_connection",
                "where": "$pull_request_id=#THIS.id AND @gh_user_id.adm_user_id=:env_user_id",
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
