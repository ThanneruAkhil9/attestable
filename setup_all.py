"""
Attestable — One-Click Setup
=============================
Generates all synthetic data needed to run the pipeline.

Run once after installing requirements:
    python setup_all.py

Then launch the demo:
    python app_gradio.py
"""
import sys
from pathlib import Path

# Make src/ importable
sys.path.insert(0, str(Path(__file__).resolve().parent))

from loguru import logger


def main():
    print("=" * 70)
    print("Attestable — One-Click Setup")
    print("=" * 70)
    print()

    # Step 1: Synthetic data
    from src.data_generation.generate_synthetic_sox import main as gen_data
    gen_data()
    print()

    # Step 2: Seed the Genome (run pipeline init which auto-seeds playbooks)
    print("[Genome seeding]")
    from src.genome.control_genome import ControlGenome, seed_genome_with_synthetic_data
    genome = ControlGenome()
    seed_genome_with_synthetic_data(genome)
    print()

    print("=" * 70)
    print("✅ Setup complete!")
    print("=" * 70)
    print()
    print("Next steps:")
    print("  1. Make sure GROQ_API_KEY is set in .env")
    print("     (free at https://console.groq.com)")
    print("  2. Launch the demo:")
    print("       python app_gradio.py")
    print()


if __name__ == "__main__":
    main()
