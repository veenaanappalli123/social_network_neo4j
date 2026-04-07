from flask import Flask, render_template, request, jsonify, redirect, url_for, session
from neo4j import GraphDatabase
from typing import List, Optional

class Database:
    def __init__(self):
        try:
            self.driver = GraphDatabase.driver(
                "bolt://localhost:7687",
                auth=("neo4j", "password")
            )
            self._init_neo4j()
        except Exception:
            print("Neo4j not running — continuing in code-only mode")
            self.driver = None

    def _init_neo4j(self):
        if not self.driver:
            return
        with self.driver.session() as session:
            session.run("""
            CREATE CONSTRAINT unique_user_id IF NOT EXISTS 
            FOR (u:User) REQUIRE u.id IS UNIQUE
            """)
            session.run("""
            CREATE CONSTRAINT unique_username IF NOT EXISTS 
            FOR (u:User) REQUIRE u.username IS UNIQUE
            """)

    # ===== USERS =====
    def create_user(self, username, name):
        if not self.driver:
            return 1
        with self.driver.session() as session:
            result = session.run("""
            MATCH (n:User)
            RETURN COALESCE(MAX(n.id), 0) + 1 AS new_id
            """)
            new_id = result.single()["new_id"]

            session.run("""
            CREATE (u:User {id:$id, username:$username, name:$name})
            """, id=new_id, username=username, name=name)

            return new_id

    def get_user(self, user_id):
        if not self.driver:
            return None
        with self.driver.session() as session:
            result = session.run("""
            MATCH (u:User {id:$id})
            RETURN u.id AS id, u.username AS username, u.name AS name
            """, id=user_id)
            r = result.single()
            return dict(r) if r else None

    def get_all_users(self):
        if not self.driver:
            return []
        with self.driver.session() as session:
            result = session.run("""
            MATCH (u:User)
            RETURN u.id AS id, u.username AS username, u.name AS name
            """)
            return [dict(r) for r in result]

    # ===== POSTS =====
    def create_post(self, user_id, content):
        if not self.driver:
            return 1
        with self.driver.session() as session:
            result = session.run("""
            MATCH (n:Post)
            RETURN COALESCE(MAX(n.id), 0) + 1 AS new_id
            """)
            new_id = result.single()["new_id"]

            session.run("""
            MATCH (u:User {id:$user_id})
            CREATE (p:Post {id:$id, content:$content, timestamp:datetime()})
            CREATE (u)-[:POSTED]->(p)
            """, user_id=user_id, id=new_id, content=content)

            return new_id

    def get_posts_by_user(self, user_id):
        if not self.driver:
            return []
        with self.driver.session() as session:
            result = session.run("""
            MATCH (u:User {id:$id})-[:POSTED]->(p)
            RETURN p.id AS id, p.content AS content, p.timestamp AS timestamp,
                   u.username AS username, u.name AS name
            ORDER BY p.timestamp DESC
            """, id=user_id)
            return [dict(r) for r in result]

    # ===== FOLLOW =====
    def follow_user(self, follower_id, followee_id):
        if not self.driver:
            return True
        with self.driver.session() as session:
            session.run("""
            MATCH (a:User {id:$follower}), (b:User {id:$followee})
            MERGE (a)-[:FOLLOWS]->(b)
            """, follower=follower_id, followee=followee_id)
        return True

    def unfollow_user(self, follower_id, followee_id):
        if not self.driver:
            return True
        with self.driver.session() as session:
            session.run("""
            MATCH (a:User {id:$follower})-[r:FOLLOWS]->(b:User {id:$followee})
            DELETE r
            """, follower=follower_id, followee=followee_id)
        return True

    def get_followers(self, user_id):
        if not self.driver:
            return []
        with self.driver.session() as session:
            result = session.run("""
            MATCH (f)-[:FOLLOWS]->(u:User {id:$id})
            RETURN DISTINCT f.id AS id, f.username AS username, f.name AS name
            """, id=user_id)
            return [dict(r) for r in result]

    def get_following(self, user_id):
        if not self.driver:
            return []
        with self.driver.session() as session:
            result = session.run("""
            MATCH (u:User {id:$id})-[:FOLLOWS]->(f)
            RETURN DISTINCT f.id AS id, f.username AS username, f.name AS name
            """, id=user_id)
            return [dict(r) for r in result]

    # ===== FEED (TASK 7 FINAL) =====
    def get_feed(self, user_id):
        if not self.driver:
            return []

        with self.driver.session() as session:
            result = session.run("""
            MATCH (u:User {id:$user_id})-[:FOLLOWS]->(f:User)-[:POSTED]->(p:Post)
            RETURN 
                p.id AS id,
                p.content AS content,
                p.timestamp AS timestamp,
                f.username AS username,
                f.name AS name
            ORDER BY p.timestamp DESC
            """, user_id=user_id)

            return [dict(r) for r in result]


# ===== FLASK =====
app = Flask(__name__)
app.secret_key = 'secret'
db = Database()

with app.app_context():
    if not db.get_all_users():
        db.create_user("alice", "Alice")
        db.create_user("bob", "Bob")
        db.create_user("charlie", "Charlie")

@app.route('/api/users')
def users():
    return jsonify(db.get_all_users())

@app.route('/api/users/<int:id>')
def user(id):
    return jsonify(db.get_user(id))

@app.route('/api/users/<int:id>/feed')
def feed(id):
    return jsonify(db.get_feed(id))

if __name__ == "__main__":
    app.run(debug=True)
