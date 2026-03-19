// Update password for admin user
db = db.getSiblingDB('LibreChat');

// Proper bcrypt hash for "admin123"
const passwordHash = '$2a$10$1wE5eV5zusIo0M/PPw0GVOfYZRHOUqAUzJSrUpKi48YTgjdsR08.6';

const result = db.users.updateOne(
  {email: 'admin@librechat.local'},
  {$set: {password: passwordHash}}
);

if (result.modifiedCount > 0) {
    print('Password updated successfully!');
    print('');
    print('Login Credentials:');
    print('  Email: admin@librechat.local');
    print('  Username: admin');
    print('  Password: admin123');
} else {
    print('User not found or password already set.');
}

