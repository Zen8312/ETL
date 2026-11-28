# ==============================================================================
# Project: SKWELA (Wela) - Student Data Processing System
# Developer / Author: Zino
# Copyright (c) 2026 Zino. All rights reserved.
# ==============================================================================
__author__ = "Zino"

from pathlib import Path

class PathConfig:
    """Centralized path management"""
    
    BASE_DIR = Path(__file__).resolve().parents[2]  # Wela/
    BACKEND_PATH = BASE_DIR / 'backend'
    DATA_PATH = BACKEND_PATH / 'data'
    
    RAW_PATH = DATA_PATH / 'raw'
    PROCESSED_PATH = DATA_PATH / 'processed'
    
    REFERENCES_PATH = RAW_PATH / 'references'
    SUBJECT_REF_PATH = REFERENCES_PATH / 'SUBJECT'
    ID_NUMBER_PATH = REFERENCES_PATH / 'ID_NUMBER'
    
    SCHOOL_YEARS_PATH = RAW_PATH / 'school_years'
    AUTH_PATH = RAW_PATH / 'auth'
    AUTH_DB_PATH = AUTH_PATH / 'users.db'
    
    # --- ADDED: Persistent Memory Path ---
    LEARNED_MAP_PATH = PROCESSED_PATH / 'learned_mappings.json'
    
    @classmethod
    def ensure_directories(cls):
        """Create necessary directories if they don't exist"""
        directories = [
            cls.PROCESSED_PATH,
            cls.SUBJECT_REF_PATH,
            cls.ID_NUMBER_PATH,
            cls.SCHOOL_YEARS_PATH,
            cls.AUTH_PATH
        ]
        for directory in directories:
            directory.mkdir(parents=True, exist_ok=True)
        return True
    
    @classmethod
    def get_state_file(cls):
        """Get path for state file"""
        return cls.PROCESSED_PATH / 'matcher_state.json'
    
    @classmethod
    def print_paths(cls):
        """Utility to print all paths for debugging"""
        print("=" * 60)
        print("PATH CONFIGURATION")
        print("=" * 60)
        print(f"BASE_DIR: {cls.BASE_DIR}")
        print(f"BACKEND_PATH: {cls.BACKEND_PATH}")
        print(f"DATA_PATH: {cls.DATA_PATH}")
        print(f"RAW_PATH: {cls.RAW_PATH}")
        print(f"PROCESSED_PATH: {cls.PROCESSED_PATH}")
        print(f"SCHOOL_YEARS_PATH: {cls.SCHOOL_YEARS_PATH}")
        print(f"SUBJECT_REF_PATH: {cls.SUBJECT_REF_PATH}")
        print(f"ID_NUMBER_PATH: {cls.ID_NUMBER_PATH}")
        print(f"LEARNED_MAP_PATH: {cls.LEARNED_MAP_PATH}")
        
        print("\nPATH EXISTENCE:")
        print(f"DATA_PATH exists: {cls.DATA_PATH.exists()}")
        print(f"RAW_PATH exists: {cls.RAW_PATH.exists()}")
        print(f"SCHOOL_YEARS_PATH exists: {cls.SCHOOL_YEARS_PATH.exists()}")
        
        if cls.SCHOOL_YEARS_PATH.exists():
            print("\nCONTENTS OF SCHOOL_YEARS_PATH:")
            for item in cls.SCHOOL_YEARS_PATH.iterdir():
                print(f"  - {item.name} {'(directory)' if item.is_dir() else '(file)'}")
