# ==============================================================================
# Project: SKWELA (Wela) - Student Data Processing System
# Developer / Author: Zino
# Copyright (c) 2026 Zino. All rights reserved.
# ==============================================================================
__author__ = "Zino"

import re
import json
import pandas as pd
from pathlib import Path
from difflib import SequenceMatcher
from backend.config.paths import PathConfig

class SubjectNormalizer:
    """Handles subject code normalization and matching"""

    def __init__(self):
        self.paths = PathConfig()
        self.normalization_patterns = [
            (r'\.', ' '),                      # Replace dots with spaces
            (r'(\d)([A-Za-z])', r'\1 \2'),     # Add space between number and letter
            (r'([A-Za-z])(\d)', r'\1 \2'),     # Add space between letter and number
            (r'\s+', ' '),                     # Remove extra spaces
        ]

        # Special subject mappings
        self.special_mappings = {
            'PE-1': 'PE 1',
            'PE-2': 'PE 2',
            'PE-3': 'PE 3',
            'PE-4': 'PE 4',
            'PE.4': 'PE 4',
        }

        self.learning_cache = self.load_learned_memory()
        self.reference_subjects = None
        self.subject_mappings = {}

    def load_learned_memory(self):
        """Loads the dictionary of previously auto-corrected subjects."""
        if self.paths.LEARNED_MAP_PATH.exists():
            try:
                with open(self.paths.LEARNED_MAP_PATH, 'r') as f:
                    return json.load(f)
            except json.JSONDecodeError:
                return {}
        return {}

    def save_learned_memory(self):
        """Saves the newly learned subjects to the dictionary."""
        with open(self.paths.LEARNED_MAP_PATH, 'w') as f:
            json.dump(self.learning_cache, f, indent=4)

    def normalize_code(self, subject_code):
        """Normalize subject code to standard format"""
        if pd.isna(subject_code):
            return ""

        code = str(subject_code).strip().upper()

        if not code:
            return ""

        # Check cache
        if code in self.learning_cache:
            return self.learning_cache[code]

        if code in self.special_mappings:
            normalized = self.special_mappings[code]
            self.learning_cache[code] = normalized
            return normalized

        original = code

        for pattern, replacement in self.normalization_patterns:
            code = re.sub(pattern, replacement, code)

        match = re.match(r'^([A-Z]+)(\d+)([A-Z]?)$', code.replace(' ', ''))
        if match:
            letters, numbers, suffix = match.groups()
            code = f"{letters} {numbers}{suffix}"

        code = re.sub(r'[^A-Z0-9 ]', '', code)
        code = code.strip()

        self.learning_cache[original] = code
        return code

    def load_reference_subjects(self, reference_file: Path, merge: bool = False):
        """Load and process reference subjects. Set merge=True to layer references chronologically."""
        try:
            suffix = reference_file.suffix.lower()
            if suffix in ['.xlsx', '.xls', '.xlsm']:
                df = pd.read_excel(reference_file)
            elif suffix == '.csv':
                df = None
                for enc in ['utf-8-sig', 'utf-8', 'latin-1', 'cp1252']:
                    try:
                        df = pd.read_csv(reference_file, encoding=enc)
                        break
                    except (UnicodeDecodeError, UnicodeError):
                        continue
                if df is None:
                    return None
            else:
                return None

            df = df.copy()
            if len(df.columns) < 2:
                return None
            df.columns = ['Subject_Code', 'Subject_Name'] + list(df.columns[2:])

            df['Subject_Code'] = df['Subject_Code'].fillna("").astype(str)
            df['Subject_Name'] = df['Subject_Name'].fillna("").astype(str)
            df['Normalized_Code'] = df['Subject_Code'].apply(self.normalize_code)
            df = df[df['Normalized_Code'] != ""]

            new_mappings = dict(zip(df['Normalized_Code'], df['Subject_Name']))
            if merge and self.subject_mappings:
                self.subject_mappings.update(new_mappings)
                if self.reference_subjects is not None:
                    self.reference_subjects = pd.concat(
                        [self.reference_subjects, df], ignore_index=True
                    ).drop_duplicates(subset=['Normalized_Code'], keep='last')
                else:
                    self.reference_subjects = df
            else:
                self.reference_subjects = df
                self.subject_mappings = new_mappings

            return df

        except Exception as e:
            print(f"Error loading reference file {reference_file}: {e}")
            return None

    def find_best_match(self, subject_code, threshold=0.8):
        """Find best matching subject using fuzzy matching"""
        normalized = self.normalize_code(subject_code)

        if not normalized:
            return subject_code, None, 0

        # Direct match
        if normalized in self.subject_mappings:
            return normalized, self.subject_mappings[normalized], 1.0

        # Fuzzy matching
        best_match = None
        best_score = 0
        best_name = None

        for ref_code, ref_name in self.subject_mappings.items():
            if not ref_code:
                continue

            score = SequenceMatcher(None, normalized, str(ref_code)).ratio()

            if score > best_score and score >= threshold:
                best_score = score
                best_match = ref_code
                best_name = ref_name

        if best_match:
            # Save fuzzy match to memory to speed up future runs
            self.learning_cache[subject_code] = best_match
            self.learning_cache[normalized] = best_match
            return best_match, best_name, best_score

        return subject_code, None, 0
