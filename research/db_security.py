"""research/db_security.py (Dec 7, owner: make sure the databases are secured). Prints table names and permission
flags only -- no rows, no connection details."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main() -> int:
    import model_store as MS
    with MS._conn(None, read=True) as (con, ph):
        cur = con.cursor()
        cur.execute("select rolname from pg_roles where rolname in ('anon','authenticated','service_role','postgres')")
        roles = [r[0] for r in cur.fetchall()]
        print("supabase API roles present:", roles)
        cur.execute("""select n.nspname, c.relname, c.relrowsecurity
                       from pg_class c join pg_namespace n on n.oid = c.relnamespace
                       where c.relkind = 'r' and n.nspname not in ('pg_catalog','information_schema')
                         and n.nspname not like 'pg_%' order by 1, 2""")
        rows = cur.fetchall()
        print(f"{len(rows)} tables")
        for sch, tbl, rls in rows:
            flags = []
            for role in ("anon", "authenticated"):
                if role in roles:
                    cur.execute("select has_table_privilege(%s, %s, 'SELECT')", (role, f'"{sch}"."{tbl}"'))
                    if cur.fetchone()[0]:
                        flags.append(f"{role}:SELECT")
            print(f"T {sch}.{tbl} rls={'on' if rls else 'OFF'} api_read={','.join(flags) or 'none'}")
        cur.execute("select count(*) from pg_policies")
        print("policies:", cur.fetchone()[0])
    return 0


if __name__ == "__main__":
    sys.exit(main())
