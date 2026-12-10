export function passwordStrength(password: string) {
  if (!password) return "Enter at least 12 characters";
  if (password.length < 12) return "Too short";
  const kinds = [/[a-z]/, /[A-Z]/, /[0-9]/, /[^\da-z]/i].filter(pattern => pattern.test(password)).length;
  return password.length >= 16 && kinds >= 3 ? "Stronger password" : "Meets minimum length";
}
