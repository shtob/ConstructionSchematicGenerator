#!/usr/bin/env python3
"""
Main entry point for Construction Design Automation Tool
Ensures proper initialization for deployment
"""

import os
from app import app, db

def initialize_app():
    """Initialize the application with proper database setup"""
    with app.app_context():
        try:
            # Create all database tables
            db.create_all()
            print("Database tables created successfully")
        except Exception as e:
            print(f"Database initialization error: {e}")

if __name__ == '__main__':
    # Initialize the application
    initialize_app()
    
    # Get port from environment or default to 5000
    port = int(os.environ.get('PORT', 5000))
    
    print("Starting Construction Design Automation Tool...")
    print(f"Available at: http://0.0.0.0:{port}")
    
    # Run the application
    app.run(host='0.0.0.0', port=port, debug=False)