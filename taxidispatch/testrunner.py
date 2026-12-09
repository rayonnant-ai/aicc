import sys
import subprocess
import os
import time
import random

def generate_seeded_matrix(seed_line):
    """
    Parses a line like 'SEED=12345 N=500 M=500' 
    and returns a list of strings representing the matrix.
    """
    parts = seed_line.split()
    seed_val = int(parts[0].split('=')[1])
    n_val = int(parts[1].split('=')[1])
    m_val = int(parts[2].split('=')[1])

    # Initialize Python's PRNG with the given seed
    random.seed(seed_val)
    
    lines = [f"{n_val} {m_val}"]
    
    # Generate the N x M matrix
    for _ in range(n_val):
        # NOTE: Adjust the (0, 1000) range if your platform uses a different bound!
        row = [str(random.randint(0, 1000)) for _ in range(m_val)]
        lines.append(" ".join(row))
        
    return lines

def run_tests(target_script, dataset_file="datasets.txt"):
    if not os.path.exists(dataset_file):
        print(f"Error: Could not find {dataset_file}")
        return

    with open(dataset_file, 'r') as f:
        content = f.read()

    blocks = content.split('---')
    passed_count = 0
    total_count = 0

    for i, block in enumerate(blocks):
        lines = block.strip().split('\n')
        
        input_lines = []
        expected_output = None
        
        for line in lines:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            
            if line.startswith('='):
                expected_output = line[1:].strip()
            elif line.startswith('SEED='):
                # Intercept the SEED command and generate the matrix dynamically
                input_lines.extend(generate_seeded_matrix(line))
            else:
                input_lines.append(line)
                
        if expected_output is None or not input_lines:
            continue
            
        total_count += 1
        input_data = '\n'.join(input_lines)

        with open('input.txt', 'w') as f:
            f.write(input_data)

        # For large matrices, it's helpful to know the size being tested
        matrix_header = input_lines[0]
        print(f"Running Test Case {total_count} (Size: {matrix_header})...", end=" ", flush=True)
        
        start_time = time.time()
        
        try:
            # Execute the target script
            result = subprocess.run(
                [sys.executable, target_script],
                capture_output=True,
                text=True,
                timeout=3.0 # Increased slightly for the 500x500 python overhead
            )
            
            elapsed_time = time.time() - start_time
            actual_output = result.stdout.strip()
            
            if actual_output == expected_output:
                print(f"✅ PASSED ({elapsed_time:.4f}s)")
                passed_count += 1
            else:
                print(f"❌ FAILED ({elapsed_time:.4f}s)")
                print(f"   Expected : {expected_output}")
                print(f"   Got      : {actual_output}")
                if result.stderr:
                    print(f"   Error    : {result.stderr.strip()}")
                    
        except subprocess.TimeoutExpired:
            print("⏳ TIMEOUT (Exceeded 3.0s)")
        except Exception as e:
            print(f"⚠️ ERROR ({e})")

    print("-" * 40)
    print(f"Results: {passed_count}/{total_count} test cases passed.")

    if os.path.exists('input.txt'):
        os.remove('input.txt')

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python runner.py <your_solution_script.py>")
        sys.exit(1)
        
    target = sys.argv[1]
    run_tests(target)