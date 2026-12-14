# bot author: DeepSeek V4-Pro-0813 (deepseek/deepseek-v4-pro-0813 via OpenRouter)
# bot author: assistant
import sys
import os
import socket
from fractions import Fraction

# Constants
MAX_ABS = 10**15          # prune values larger than this during generation
SIZE_LIMIT = 10**60       # actual limit from spec
C_HALF = 10               # generate expressions up to this cost
C_MAX = 20                # maximum total cost for combined expressions

def valid_value(v):
    """Check if a Fraction is within our pruning bound (and thus within size limit)."""
    return abs(v.numerator) <= MAX_ABS and abs(v.denominator) <= MAX_ABS

def generate_expressions(d, max_cost):
    """
    Generate all expressions using only digit d with cost <= max_cost.
    Returns dict mapping Fraction value -> (cost, expression_string).
    """
    best = {}                     # value -> (cost, expr)
    by_cost = [[] for _ in range(max_cost + 1)]

    for c in range(1, max_cost + 1):
        new_entries = []          # list of (value, expr) for this cost
        seen_this_cost = set()    # avoid duplicates within same cost

        # Literal: d repeated c times
        lit_str = str(d) * c
        lit_val = Fraction(int(lit_str))
        if valid_value(lit_val) and lit_val not in best:
            new_entries.append((lit_val, lit_str))
            seen_this_cost.add(lit_val)

        # Combine two subexpressions of costs c1 and c2
        for c1 in range(1, c):
            c2 = c - c1
            for a in by_cost[c1]:
                expr_a = best[a][1]
                for b in by_cost[c2]:
                    expr_b = best[b][1]

                    # Addition
                    res = a + b
                    if valid_value(res) and res not in best and res not in seen_this_cost:
                        new_entries.append((res, f"({expr_a})+({expr_b})"))
                        seen_this_cost.add(res)

                    # Subtraction
                    res = a - b
                    if valid_value(res) and res not in best and res not in seen_this_cost:
                        new_entries.append((res, f"({expr_a})-({expr_b})"))
                        seen_this_cost.add(res)

                    # Multiplication
                    res = a * b
                    if valid_value(res) and res not in best and res not in seen_this_cost:
                        new_entries.append((res, f"({expr_a})*({expr_b})"))
                        seen_this_cost.add(res)

                    # Division
                    if b != 0:
                        res = a / b
                        if valid_value(res) and res not in best and res not in seen_this_cost:
                            new_entries.append((res, f"({expr_a})/({expr_b})"))
                            seen_this_cost.add(res)

                    # Power
                    if b.denominator == 1 and -64 <= b.numerator <= 64:
                        e = b.numerator
                        if e >= 0:
                            try:
                                res = a ** e
                            except (OverflowError, ZeroDivisionError):
                                continue
                        else:
                            if a == 0:
                                continue
                            try:
                                res = Fraction(1, 1) / (a ** (-e))
                            except (OverflowError, ZeroDivisionError):
                                continue
                        if valid_value(res) and res not in best and res not in seen_this_cost:
                            new_entries.append((res, f"({expr_a})^({expr_b})"))
                            seen_this_cost.add(res)

        # Add all new entries for this cost to best and by_cost
        for val, expr in new_entries:
            if val not in best:
                best[val] = (c, expr)
                by_cost[c].append(val)

    return best

def find_expression(target, best, max_total_cost):
    """
    Try to find an expression for target using values in best.
    First check direct lookup, then try combining two expressions.
    Returns expression string or None.
    """
    target_frac = Fraction(target, 1)

    # Direct lookup
    if target_frac in best:
        cost, expr = best[target_frac]
        if cost <= max_total_cost:
            return expr

    best_expr = None
    best_cost = max_total_cost + 1

    # Try combinations: a op b = target
    for a, (cost_a, expr_a) in best.items():
        if cost_a >= best_cost:
            continue

        # Addition: a + b = target  => b = target - a
        b = target_frac - a
        if b in best:
            cost_b = best[b][0]
            total = cost_a + cost_b
            if total < best_cost:
                best_cost = total
                best_expr = f"({expr_a})+({best[b][1]})"

        # Subtraction: a - b = target  => b = a - target
        b = a - target_frac
        if b in best:
            cost_b = best[b][0]
            total = cost_a + cost_b
            if total < best_cost:
                best_cost = total
                best_expr = f"({expr_a})-({best[b][1]})"

        # Multiplication: a * b = target  => b = target / a (if a != 0)
        if a != 0:
            b = target_frac / a
            if b in best:
                cost_b = best[b][0]
                total = cost_a + cost_b
                if total < best_cost:
                    best_cost = total
                    best_expr = f"({expr_a})*({best[b][1]})"

        # Division: a / b = target  => b = a / target (if target != 0 and a != 0)
        if target != 0 and a != 0:
            b = a / target_frac
            if b in best:
                cost_b = best[b][0]
                total = cost_a + cost_b
                if total < best_cost:
                    best_cost = total
                    best_expr = f"({expr_a})/({best[b][1]})"

        # Power is intentionally omitted from combination step;
        # power expressions are already generated in the DP.

    return best_expr

def main():
    # 1. Read BOTNAME
    botname = os.environ.get('BOTNAME')
    if not botname:
        sys.exit(1)

    # 2. Connect to server
    try:
        sock = socket.create_connection(('localhost', 7474))
    except Exception:
        sys.exit(1)

    # 3. Send BOTNAME
    sock.sendall((botname + '\n').encode())

    # Use line-buffered file for reading/writing
    f = sock.makefile('rw', buffering=1)

    try:
        while True:
            line = f.readline()
            if not line:
                break
            line = line.strip()
            if not line:
                continue

            if line.startswith('ROUND'):
                parts = line.split()
                round_num = int(parts[1])
                d = int(parts[2])
                n = int(parts[3])

                # Read all TARGET lines
                targets = []
                for _ in range(n):
                    tline = f.readline().strip()
                    tparts = tline.split()
                    targets.append(int(tparts[2]))

                # Generate expressions for this digit
                best = generate_expressions(d, C_HALF)

                # Answer each target
                for i, target in enumerate(targets):
                    expr = find_expression(target, best, C_MAX)
                    if expr is None:
                        # Fallback: send a valid but wrong expression (single digit)
                        expr = str(d)
                    # Ensure no spaces and length <= 500
                    if ' ' in expr or len(expr) > 500:
                        expr = str(d)  # fallback
                    f.write(f"EXPR {round_num} {i} {expr}\n")
                    f.flush()

                # Read OK/INVALID
                result = f.readline().strip()
                # Read END_ROUND
                end_line = f.readline().strip()
                # Continue to next ROUND

            elif line.startswith('TOURNAMENT_END'):
                break
            # Ignore any other lines (should not happen)
    finally:
        try:
            f.close()
        except Exception:
            pass
        try:
            sock.close()
        except Exception:
            pass

if __name__ == '__main__':
    main()
