class Table:
    def config_db(self, pkg):
        tbl = pkg.table(
            "git_host",
            pkey="id",
            name_long="Git Host",
            name_plural="Git Hosts",
            caption_field="description",
            lookup=True,
        )
        tbl.options().sysFields()
        tbl.column("description", name_long="Description", notnull=True)
        tbl.column("url", unique=True, name_long="API URL", notnull=True)
        tbl.column(
            "type",
            size=":10",
            name_long="Type",
            notnull=True,
            comment="Choices: github:GitHub,forgejo:Forgejo",
        )
        tbl.column("token_ref", name_long="Token reference")
        tbl.column("webhook_secret_ref", name_long="Webhook secret reference")
