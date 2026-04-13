import argparse

def generate_amplitude(output_file, cycles, p_max, p_min):
    print(f"Generating Fatigue Amplitude Table (Manual Integer Steps)...")
    print(f"Cycles: {cycles}")
    print(f"Max Amplitude: {p_max}")
    print(f"Min Amplitude: {p_min}")
    
    with open(output_file, 'w') as f:
        # Initial point at time = 0
        f.write("0.0, 0.0\n")
        
        # Every cycle has 4 time increments
        for n in range(cycles):
            t_base = n * 4
            f.write(f"{t_base + 1.0:.1f}, {p_max:.8g}\n")
            f.write(f"{t_base + 2.0:.1f}, 0.0\n")
            f.write(f"{t_base + 3.0:.1f}, {p_min:.8g}\n")
            
            # Write the end of the cycle only if it's the very last point,
            # or we can just write it. Actually, printing it explicitly is safe.
            f.write(f"{t_base + 4.0:.1f}, 0.0\n")
            
    print(f"File {output_file} successfully created!")
    print(f"Total time steps covered: {cycles * 4.0}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate Abaqus Manual Step Amplitude")
    parser.add_argument("--out", type=str, default="Amplitude.txt", help="Output file name")
    parser.add_argument("--N", type=int, default=250, help="Number of fatigue cycles")
    parser.add_argument("--Pmax", type=float, default=0.002, help="Maximum amplitude (e.g. at step 1)")
    parser.add_argument("--Pmin", type=float, default=-0.002, help="Minimum amplitude (e.g. at step 3)")
    
    args = parser.parse_args()
    
    generate_amplitude(args.out, args.N, args.Pmax, args.Pmin)
