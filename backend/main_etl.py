# ==============================================================================
# Project: SKWELA (Wela) - Student Data Processing System
# Developer / Author: Zino
# Copyright (c) 2026 Zino. All rights reserved.
# ==============================================================================
__author__ = "Zino"

import sys
sys.dont_write_bytecode = True

from pathlib import Path

# Add project root directory to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.config.paths import PathConfig
from backend.etl.subject_matcher_etl import SubjectMatcherETL
from backend.etl.selection_interface import SelectionInterface

def main():
    """Main execution function"""
    
    # Initialize paths
    paths = PathConfig()
    paths.ensure_directories()
    
    # Print paths for verification
    paths.print_paths()
    
    # Main loop
    while True:
        # Initialize interface and get selections
        interface = SelectionInterface(paths)
        selections = interface.prompt_user()
        
        if not selections:
            print("No valid selections made. Exiting.")
            break
        
        # Display summary
        print("\n" + "=" * 60)
        print("SELECTION SUMMARY")
        print("=" * 60)
        print(f"School Year:     {selections['school_year']}")
        print(f"Semester:        {selections['semester']}")
        print(f"Department:      {selections['department']}")
        if selections.get('specialization') and selections['specialization'] != selections['department']:
            print(f"Specialization:  {selections['specialization']}")
        print(f"Processing Mode: {'Bulk' if selections['bulk_mode'] else 'Single File'}")
        print("=" * 60)
        
        # Confirm
        confirm = input("\nProceed with processing? (y/n): ").lower()
        if confirm != 'y':
            print("Processing cancelled.")
            break
        
        # Run ETL
        etl = SubjectMatcherETL()
        output_dir = etl.run_etl(selections, paths)
        
        if output_dir:
            print(f"\n✅ Processing complete! Output saved to: {output_dir}")
        else:
            print("\n❌ Processing failed or no files to process.")
        
        # Ask if user wants to process more files
        print("\n" + "=" * 60)
        more = input("Process more files? (y/n): ").lower()
        if more != 'y':
            print("\nThank you for using Subject Matcher ETL with Student ID Matching!")
            break
        else:
            print("\n" + "=" * 60)
            print("Starting new processing session...")
            print("=" * 60)

if __name__ == "__main__":
    main()
