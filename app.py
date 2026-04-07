# social_network.py
from flask import Flask, render_template, request, jsonify, redirect, url_for, session
import sqlite3
from neo4j import GraphDatabase  # ✅ NEW
from dataclasses import dataclass
from typing import List, Optional

# ======================
# Database Access Layer
# ======================
class Database:
    def __init__(self, db_name='social_network.db'):
        self.db_name = db_name
        
        # SQLite (still used for now)
        self._init_db()
        
        # ✅ Neo4j connection (NEW)
        self.driver = GraphDatabase.driver(
            "bolt://localhost:7687",
            auth=("neo4j", "password")  
        )
        
        # ✅ Initialize Neo4j constraints
        self._init_neo4j()
    
    def _init_db(self):
        with self._get_connection() as conn:
            conn.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    username TEXT UNIQUE NOT NULL,
                    name TEXT NOT NULL
                )
            ''')
            
            conn.execute('''
                CREATE TABLE IF NOT EXISTS posts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(user_id) REFERENCES users(id)
                )
            ''')
            
            conn.execute('''
                CREATE TABLE IF NOT EXISTS followers (
                    follower_id INTEGER NOT NULL,
                    followee_id INTEGER NOT NULL,
                    PRIMARY KEY(follower_id, followee_id),
                    FOREIGN KEY(follower_id) REFERENCES users(id),
                    FOREIGN KEY(followee_id) REFERENCES users(id)
                )
            ''')
    
    # ✅ NEW FUNCTION (Task 2)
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
    
    def _get_connection(self):
        return sqlite3.connect(self.db_name)
    
    # User operations
    def create_user(self, username: str, name: str) -> int:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('INSERT INTO users (username, name) VALUES (?, ?)', (username, name))
            return cursor.lastrowid
    
    def get_user(self, user_id: int) -> Optional[dict]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT id, username, name FROM users WHERE id = ?', (user_id,))
            row = cursor.fetchone()
            return {'id': row[0], 'username': row[1], 'name': row[2]} if row else None
    
    def get_all_users(self) -> List[dict]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('SELECT id, username, name FROM users')
            return [{'id': row[0], 'username': row[1], 'name': row[2]} for row in cursor.fetchall()]
    
    # Post operations
    def create_post(self, user_id: int, content: str) -> int:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('INSERT INTO posts (user_id, content) VALUES (?, ?)', (user_id, content))
            return cursor.lastrowid
    
    def get_posts_by_user(self, user_id: int) -> List[dict]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT p.id, p.content, p.timestamp, u.username, u.name 
                FROM posts p JOIN users u ON p.user_id = u.id 
                WHERE p.user_id = ?
                ORDER BY p.timestamp DESC
            ''', (user_id,))
            return [{
                'id': row[0],
                'content': row[1],
                'timestamp': row[2],
                'username': row[3],
                'name': row[4]
            } for row in cursor.fetchall()]
    
    def get_feed(self, user_id: int) -> List[dict]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT p.id, p.content, p.timestamp, u.username, u.name 
                FROM posts p 
                JOIN users u ON p.user_id = u.id
                JOIN followers f ON p.user_id = f.followee_id
                WHERE f.follower_id = ?
                ORDER BY p.timestamp DESC
            ''', (user_id,))
            return [{
                'id': row[0],
                'content': row[1],
                'timestamp': row[2],
                'username': row[3],
                'name': row[4]
            } for row in cursor.fetchall()]
    
    # Follow operations
    def follow_user(self, follower_id: int, followee_id: int) -> bool:
        with self._get_connection() as conn:
            try:
                conn.execute('INSERT INTO followers (follower_id, followee_id) VALUES (?, ?)', 
                           (follower_id, followee_id))
                return True
            except sqlite3.IntegrityError:
                return False
    
    def get_followers(self, user_id: int) -> List[dict]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT u.id, u.username, u.name 
                FROM followers f 
                JOIN users u ON f.follower_id = u.id
                WHERE f.followee_id = ?
            ''', (user_id,))
            return [{'id': row[0], 'username': row[1], 'name': row[2]} for row in cursor.fetchall()]
    
    def get_following(self, user_id: int) -> List[dict]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('''
                SELECT u.id, u.username, u.name 
                FROM followers f 
                JOIN users u ON f.followee_id = u.id
                WHERE f.follower_id = ?
            ''', (user_id,))
            return [{'id': row[0], 'username': row[1], 'name': row[2]} for row in cursor.fetchall()]

    def unfollow_user(self, follower_id: int, followee_id: int) -> bool:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute('DELETE FROM followers WHERE follower_id = ? AND followee_id = ?', 
                        (follower_id, followee_id))
            return cursor.rowcount > 0

# ======================
# Web Application (UNCHANGED)
# ======================
app = Flask(__name__)
app.secret_key = 'your_secret_key_here'
db = Database()

# Sample data initialization
with app.app_context():
    if not db.get_all_users():
        db.create_user('alice', 'Alice Smith')
        db.create_user('bob', 'Bob Johnson')
        db.create_user('charlie', 'Charlie Brown')

# API + Routes (UNCHANGED)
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
    return jsonify({'success': success}), 201 if success else 200

# Frontend routes unchanged...
if __name__ == '__main__':
    app.run(debug=True)
