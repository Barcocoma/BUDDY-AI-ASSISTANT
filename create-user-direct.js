// Direct user creation script for LibreChat
const mongoose = require('mongoose');
const bcrypt = require('bcryptjs');

// User credentials
const email = 'admin@librechat.local';
const username = 'admin';
const name = 'Admin User';
const password = 'admin123';

// MongoDB connection
const MONGO_URI = process.env.MONGO_URI || 'mongodb://mongodb:27017/LibreChat';

async function createUser() {
  try {
    await mongoose.connect(MONGO_URI);
    console.log('Connected to MongoDB');

    // Check if user exists
    const User = mongoose.model('User', new mongoose.Schema({}, { strict: false }));
    const existingUser = await User.findOne({ $or: [{ email }, { username }] });
    
    if (existingUser) {
      console.log('User already exists!');
      console.log('Email:', email);
      console.log('Username:', username);
      console.log('Password:', password);
      process.exit(0);
    }

    // Hash password
    const saltRounds = 10;
    const hashedPassword = await bcrypt.hash(password, saltRounds);

    // Create user
    const user = new User({
      email,
      username,
      name,
      password: hashedPassword,
      emailVerified: true,
      role: 'ADMIN',
      provider: 'local',
      createdAt: new Date(),
      updatedAt: new Date()
    });

    await user.save();
    
    console.log('');
    console.log('========================================');
    console.log('User created successfully!');
    console.log('========================================');
    console.log('');
    console.log('Login Credentials:');
    console.log('  Email:', email);
    console.log('  Username:', username);
    console.log('  Password:', password);
    console.log('');
    console.log('You can now login at: http://localhost:80');
    
    process.exit(0);
  } catch (error) {
    console.error('Error:', error.message);
    process.exit(1);
  }
}

createUser();

