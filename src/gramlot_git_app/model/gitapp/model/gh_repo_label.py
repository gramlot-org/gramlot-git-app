class Table:
    def config_db(self, pkg):
        tbl = pkg.table(
            "gh_repo_label",
            pkey="id",
            name_long="Repository Label",
            name_plural="Repository Labels",
            caption_field="name",
        )
        tbl.options().sysFields()
        tbl.column("git_host_id", size="22", group="_", name_long="Git Host").relation(
            "git_host.id", relation_name="repo_labels", foreign_key=True, onDelete="raise"
        )
        tbl.column("github_id", dtype="L", indexed=True, name_long="GitHub ID")
        tbl.compositeColumn("host_github_id", columns="git_host_id,github_id", unique=True)
        tbl.column("repository_id", size="22", group="_", name_long="Repository").relation(
            "repository.id", relation_name="labels", foreign_key=True, onDelete="cascade"
        )
        tbl.column("name", name_long="Name")
        tbl.column("color", size=":10", name_long="Color")
        tbl.column("description", name_long="Description")
        tbl.compositeColumn("repo_label", columns="repository_id,name", unique=True)
