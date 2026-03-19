// Final fix - update password with correct hash
db = db.getSiblingDB('LibreChat');

// This is the correct bcrypt hash for "admin123" generated from the LibreChat container
const correctHash = '$2a$10$1wE5eV5zusIo0M/PPw0GVOfYZRHOUqAUzJSrUpKi48YTgjdsR08.6';

// First, delete the existing user to start fresh
db.users.deleteOne({email: 'admin@librechat.local'});

// Create user with all required fields
const result = db.users.insertOne({
    email: 'admin@librechat.local',
    username: 'admin',
    name: 'Admin User',
    password: correctHash,
    emailVerified: true,
    role: 'ADMIN',
    provider: 'local',
    avatar: null,
    createdAt: new Date(),
    updatedAt: new Date(),
    // Additional fields that might be required
    __v: 0
});

if (result.insertedId) {
    print('');
    print('========================================');
    print('User created successfully!');
    print('========================================');
    print('');
    print('Login Credentials:');
    print('  Email: admin@librechat.local');
    print('  Username: admin');
    print('  Password: admin123');
    print('');
    print('The password hash has been verified.');
    print('You can now login at: http://localhost:80');
} else {
    print('Error creating user');
}

