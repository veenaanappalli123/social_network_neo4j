from flask import Flask, render_template, request, jsonify, redirect, url_for, session
from neo4j import GraphDatabase
from typing import List, Optional

# ======================
# Database Access Layer
# ======================
class Database:
    def __init__(self):
        self.driver = GraphDatabase.driver(
            "bolt://localhost:7687",
            auth=("neo4j", "password")  # change password
        )
        self._init_neo4j()

    def _init_neo4j(self):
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
    # User operations
    # ======================
    def create_user(self, username: str, name: str) -> int:
        with self.driver.session() as session:
            result = session.run("""
            CREATE (u:User {username: $username, name: $name})
            RETURN id(u) as id
            """, username=username, name=name)
            
            return result.single()["id"]

    def get_user(self, user_id: int) -> Optional[dict]:
        with self.driver.session() as session:
            result = session.run("""
            MATCH (u:User)
            WHERE id(u) = $user_id
            RETURN id(u) as id, u.username as username, u.name as name
            """, user_id=user_id)
            
            record = result.single()
            return dict(record) if record else None

    def get_all_users(self) -> List[dict]:
        with self.driver.session() as session:
            result = session.run("""
            MATCH (u:User)
            RETURN id(u) as id, u.username as username, u.name as name
            """)
            
            return [dict(record) for record in result]

    # ======================
    # Post operations
    # ======================
    def create_post(self, user_id: int, content: str) -> int:
        with self.driver.session() as session:
            result = session.run("""
            MATCH (u:User)
            WHERE id(u) = $user_id
            CREATE (p:Post {content: $content, timestamp: datetime()})
            CREATE (u)-[:POSTED]->(p)
            RETURN id(p) as id
            """, user_id=user_id, content=content)
            
            return result.single()["id"]

    def get_posts_by_user(self, user_id: int) -> List[dict]:
        with self.driver.session() as session:
            result = session.run("""
            MATCH (u:User)-[:POSTED]->(p:Post)
            WHERE id(u) = $user_id
            RETURN id(p) as id, p.content as content, p.timestamp as timestamp,
                   u.username as username, u.name as name
            ORDER BY p.timestamp DESC
            """, user_id=user_id)
            
            return [dict(record) for record in result]

    # ======================
    # Follow operations
    # ======================
    def follow_user(self, follower_id: int, followee_id: int) -> bool:
        with self.driver.session() as session:
            session.run("""
            MATCH (a:User), (b:User)
            WHERE id(a) = $follower_id AND id(b) = $followee_id
            MERGE (a)-[:FOLLOWS]->(b)
            """, follower_id=follower_id, followee_id=followee_id)
            return True

    def unfollow_user(self, follower_id: int, followee_id: int) -> bool:
        with self.driver.session() as session:
            session.run("""
            MATCH (a:User)-[r:FOLLOWS]->(b:User)
            WHERE id(a) = $follower_id AND id(b) = $followee_id
            DELETE r
            """, follower_id=follower_id, followee_id=followee_id)
            return True

    def get_followers(self, user_id: int) -> List[dict]:
        with self.driver.session() as session:
            result = session.run("""
            MATCH (f:User)-[:FOLLOWS]->(u:User)
            WHERE id(u) = $user_id
            RETURN id(f) as id, f.username as username, f.name as name
            """, user_id=user_id)
            
            return [dict(record) for record in result]

    def get_following(self, user_id: int) -> List[dict]:
        with self.driver.session() as session:
            result = session.run("""
            MATCH (u:User)-[:FOLLOWS]->(f:User)
            WHERE id(u) = $user_id
            RETURN id(f) as id, f.username as username, f.name as name
            """, user_id=user_id)
            
            return [dict(record) for record in result]

    # ======================
    # Feed
    # ======================
    def get_feed(self, user_id: int) -> List[dict]:
        with self.driver.session() as session:
            result = session.run("""
            MATCH (u:User)-[:FOLLOWS]->(f)-[:POSTED]->(p)
            WHERE id(u) = $user_id
            RETURN id(p) as id, p.content as content, p.timestamp as timestamp,
                   f.username as username, f.name as name
            ORDER BY p.timestamp DESC
            """, user_id=user_id)
            
            return [dict(record) for record in result]


# ======================
# Flask App (UNCHANGED)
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
