from flask import Flask, render_template, request, jsonify, redirect, url_for, session
from neo4j import GraphDatabase
from typing import List, Optional

# ======================
# Database Access Layer
# ======================
class Database:
    def __init__(self):
        try:
            self.driver = GraphDatabase.driver(
                "bolt://localhost:7687",
                auth=("neo4j", "password")  # change if needed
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

    # ======================
    # User operations (Task 4)
    # ======================
    def create_user(self, username: str, name: str) -> int:
        if not self.driver:
            return 1

        with self.driver.session() as session:
            result = session.run("""
            MATCH (n:User)
            RETURN COALESCE(MAX(n.id), 0) + 1 AS new_id
            """)
            new_id = result.single()["new_id"]

            session.run("""
            CREATE (u:User {id: $id, username: $username, name: $name})
            """, id=new_id, username=username, name=name)

            return new_id

    def get_user(self, user_id: int) -> Optional[dict]:
        if not self.driver:
            return None

        with self.driver.session() as session:
            result = session.run("""
            MATCH (u:User {id: $user_id})
            RETURN u.id AS id, u.username AS username, u.name AS name
            """, user_id=user_id)

            record = result.single()
            return dict(record) if record else None

    def get_all_users(self) -> List[dict]:
        if not self.driver:
            return []

        with self.driver.session() as session:
            result = session.run("""
            MATCH (u:User)
            RETURN u.id AS id, u.username AS username, u.name AS name
            """)

            return [dict(record) for record in result]

    # ======================
    # Post operations (Task 5)
    # ======================
    def create_post(self, user_id: int, content: str) -> int:
        if not self.driver:
            return 1

        with self.driver.session() as session:
            result = session.run("""
            MATCH (n:Post)
            RETURN COALESCE(MAX(n.id), 0) + 1 AS new_id
            """)
            new_id = result.single()["new_id"]

            session.run("""
            MATCH (u:User {id: $user_id})
            CREATE (p:Post {
                id: $id,
                content: $content,
                timestamp: datetime()
            })
            CREATE (u)-[:POSTED]->(p)
            """, user_id=user_id, id=new_id, content=content)

            return new_id

    def get_posts_by_user(self, user_id: int) -> List[dict]:
        if not self.driver:
            return []

        with self.driver.session() as session:
            result = session.run("""
            MATCH (u:User {id: $user_id})-[:POSTED]->(p:Post)
            RETURN 
                p.id AS id,
                p.content AS content,
                p.timestamp AS timestamp,
                u.username AS username,
                u.name AS name
            ORDER BY p.timestamp DESC
            """, user_id=user_id)

            return [dict(record) for record in result]

    # ======================
    # Follow operations
    # ======================
    def follow_user(self, follower_id: int, followee_id: int) -> bool:
        if not self.driver:
            return True

        with self.driver.session() as session:
            session.run("""
            MATCH (a:User {id: $follower_id}), (b:User {id: $followee_id})
            MERGE (a)-[:FOLLOWS]->(b)
            """, follower_id=follower_id, followee_id=followee_id)

            return True

    def unfollow_user(self, follower_id: int, followee_id: int) -> bool:
        if not self.driver:
            return True

        with self.driver.session() as session:
            session.run("""
            MATCH (a:User {id: $follower_id})-[r:FOLLOWS]->(b:User {id: $followee_id})
            DELETE r
            """, follower_id=follower_id, followee_id=followee_id)

            return True

    def get_followers(self, user_id: int) -> List[dict]:
        if not self.driver:
            return []

        with self.driver.session() as session:
            result = session.run("""
            MATCH (f:User)-[:FOLLOWS]->(u:User {id: $user_id})
            RETURN f.id AS id, f.username AS username, f.name AS name
            """, user_id=user_id)

            return [dict(record) for record in result]

    def get_following(self, user_id: int) -> List[dict]:
        if not self.driver:
            return []

        with self.driver.session() as session:
            result = session.run("""
            MATCH (u:User {id: $user_id})-[:FOLLOWS]->(f:User)
            RETURN f.id AS id, f.username AS username, f.name AS name
            """, user_id=user_id)

            return [dict(record) for record in result]

    # ======================
    # Feed
    # ======================
    def get_feed(self, user_id: int) -> List[dict]:
        if not self.driver:
            return []

        with self.driver.session() as session:
            result = session.run("""
            MATCH (u:User {id: $user_id})-[:FOLLOWS]->(f)-[:POSTED]->(p)
            RETURN p.id AS id, p.content AS content, p.timestamp AS timestamp,
                   f.username AS username, f.name AS name
            ORDER BY p.timestamp DESC
            """, user_id=user_id)

            return [dict(record) for record in result]


# ======================
# Flask App
# ======================
app = Flask(__name__)
app.secret_key = 'your_secret_key_here'
db = Database()

with app.app_context():
    if not db.get_all_users():
        db.create_user('alice', 'Alice Smith')
        db.create_user('bob', 'Bob Johnson')
        db.create_user('charlie', 'Charlie Brown')

@app.route('/api/users', methods=['GET'])
def api_get_users():
    return jsonify(db.get_all_users())

@app.route('/api/users/<int:user_id>', methods=['GET'])
def api_get_user(user_id):
    user = db.get_user(user_id)
    return jsonify(user) if user else ('User not found', 404)

@app.route('/api/users/<int:user_id>/posts', methods=['GET'])
def api_get_user_posts(user_id):
    return jsonify(db.get_posts_by_user(user_id))

@app.route('/api/users/<int:user_id>/feed', methods=['GET'])
def api_get_user_feed(user_id):
    return jsonify(db.get_feed(user_id))

@app.route('/api/users/<int:user_id>/followers', methods=['GET'])
def api_get_user_followers(user_id):
    return jsonify(db.get_followers(user_id))

@app.route('/api/users/<int:user_id>/following', methods=['GET'])
def api_get_user_following(user_id):
    return jsonify(db.get_following(user_id))

@app.route('/api/posts', methods=['POST'])
def api_create_post():
    data = request.get_json()
    post_id = db.create_post(data['user_id'], data['content'])
    return jsonify({'post_id': post_id}), 201

@app.route('/api/follow', methods=['POST'])
def api_follow_user():
    data = request.get_json()
    success = db.follow_user(data['follower_id'], data['followee_id'])
    return jsonify({'success': success}), 201

@app.route('/')
def home():
    users = db.get_all_users()
    current_user = None
    if 'user_id' in session:
        current_user = db.get_user(session['user_id'])
    return render_template('index.html', users=users, current_user=current_user)

if __name__ == '__main__':
    app.run(debug=True)
