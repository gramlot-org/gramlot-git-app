class Table:
    def config_db(self, pkg):
        tbl = pkg.table(
            "gh_user",
            pkey="id",
            name_long="GitHub User",
            name_plural="GitHub Users",
            caption_field="login",
        )
        tbl.options().sysFields()
        tbl.column("git_host_id", size="22", group="_", name_long="Git Host").relation(
            "git_host.id", relation_name="users", foreign_key=True, onDelete="raise"
        )
        tbl.column("github_id", dtype="L", indexed=True, name_long="GitHub ID")
        tbl.compositeColumn("host_github_id", columns="git_host_id,github_id", unique=True)
        tbl.column("login", indexed=True, name_long="Login name")
        tbl.column("avatar_url", name_long="Avatar URL")
        tbl.column("html_url", name_long="Profile URL")
        tbl.column("user_type", size=":32", indexed=True, name_long="Type")
        tbl.column("metadata", dtype="X", name_long="Metadata")
        tbl.column("adm_user_id", size="22", group="_", name_long="Adm User").relation(
            "adm.user.id", relation_name="gh_accounts", foreign_key=True, onDelete="setnull"
        )
        tbl.compositeColumn("adm_user_host", columns="adm_user_id,git_host_id", unique=True)
