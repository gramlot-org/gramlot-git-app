class Table:
    def config_db(self, pkg):
        tbl = pkg.table(
            "gh_user_connection",
            pkey="id",
            name_long="GitHub User Connection",
            name_plural="GitHub User Connections",
        )
        tbl.options().sysFields()
        tbl.column("gh_user_id", size="22", group="_", name_long="GitHub User").relation(
            "gh_user.id", relation_name="connections", foreign_key=True, onDelete="cascade"
        )
        tbl.column("repo_role_code", size=":32", group="_", name_long="Repository Role").relation(
            "repo_role.code", relation_name="user_connections", foreign_key=True, onDelete="raise"
        )
        tbl.column(
            "membership",
            size=":10",
            group="_",
            name_long="Membership",
            comment="Choices: owner:Owner,member:Member",
        )
        tbl.formulaColumn(
            "connection_type",
            "\n            CASE\n                WHEN $issue_id IS NOT NULL THEN 'issue'\n                WHEN $pull_request_id IS NOT NULL THEN 'pull_request'\n                WHEN $organization_id IS NOT NULL THEN 'organization'\n                WHEN $repository_id IS NOT NULL THEN 'repository'\n            END\n        ",
            name_long="Connection Type",
        )
        tbl.column("issue_id", size="22", group="_", name_long="Issue").relation(
            "issue.id", relation_name="user_connections", foreign_key=True, onDelete="cascade"
        )
        tbl.column("pull_request_id", size="22", group="_", name_long="Pull Request").relation(
            "pull_request.id",
            relation_name="user_connections",
            foreign_key=True,
            onDelete="cascade",
        )
        tbl.column("organization_id", size="22", group="_", name_long="Organization").relation(
            "organization.id",
            relation_name="user_connections",
            foreign_key=True,
            onDelete="cascade",
        )
        tbl.column("repository_id", size="22", group="_", name_long="Repository").relation(
            "repository.id", relation_name="user_connections", foreign_key=True, onDelete="cascade"
        )
