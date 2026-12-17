class Table:
    def config_db(self, pkg):
        tbl = pkg.table(
            "branch_commit", pkey="id", name_long="Branch Commit", name_plural="Branch Commits"
        )
        tbl.options().sysFields()
        tbl.column("branch_id", size="22", group="_", name_long="Branch").relation(
            "branch.id", relation_name="branch_commits", foreign_key=True, onDelete="cascade"
        )
        tbl.column("commit_id", size="22", group="_", name_long="Commit").relation(
            "commit.id", relation_name="branch_commits", foreign_key=True, onDelete="cascade"
        )
        tbl.compositeColumn("branch_commit_unique", columns="branch_id,commit_id", unique=True)
