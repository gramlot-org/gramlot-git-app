class Table:
    def config_db(self, pkg):
        tbl = pkg.table(
            "repo_role",
            pkey="code",
            name_long="Repository Role",
            name_plural="Repository Roles",
            caption_field="name",
            lookup=True,
        )
        tbl.options().sysFields(id=False)
        tbl.column("code", size=":32", name_long="Code")
        tbl.column("name", name_long="Name")
        tbl.column(
            "repo_level",
            size=":16",
            name_long="Repository Level",
            comment="Choices: read,triage,push,maintain,admin",
        )
