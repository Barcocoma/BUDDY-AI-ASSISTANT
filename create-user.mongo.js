// MongoDB script to create admin user
db = db.getSiblingDB('LibreChat');

// Check if user exists
const existingUser = db.users.findOne({$or: [{email: 'admin@librechat.local'}, {username: 'admin'}]});

if (existingUser) {
    print('User already exists!');
    print('Email: admin@librechat.local');
    print('Username: admin');
    print('Password: admin123');
} else {
    // Password hash for "admin123" - bcrypt with 10 rounds
    const passwordHash = '$2a$10$N9qo8uLOickgx2ZMRZoMyeIjZAgcfl7p92ldGxad68LJZdL17lhWy';
    
    db.users.insertOne({
        email: 'admin@librechat.local',
        username: 'admin',
        name: 'Admin User',
        password: passwordHash,
        emailVerified: true,
        role: 'ADMIN',
        provider: 'local',
        avatar: null,
        createdAt: new Date(),
        updatedAt: new Date()
    });
    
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
    print('You can now login at: http://localhost:80');
}
