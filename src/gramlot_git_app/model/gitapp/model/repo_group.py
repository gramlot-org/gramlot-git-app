class Table:
    def config_db(self, pkg):
        tbl = pkg.table(
            "repo_group",
            pkey="code",
            name_long="Repository Group",
            name_plural="Repository Groups",
            caption_field="name",
            lookup=True,
        )
        tbl.options().sysFields(id=False)
        tbl.column("code", size=":32", name_long="Code")
        tbl.column("name", name_long="Name")
        tbl.column("description", name_long="Description")
        tbl.column("color", name_long="Color")
        tbl.column("organization_id", size="22", group="_", name_long="").relation(
            "organization.id", relation_name="repo_groups", foreign_key=True, onDelete="cascade"
        )
