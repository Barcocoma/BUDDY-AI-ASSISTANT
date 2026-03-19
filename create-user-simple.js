// Simple user creation using LibreChat's existing code
const path = require('path');
process.chdir('/app');

// Set up module alias
require('module-alias')({ base: path.resolve(__dirname, 'LibreChat', 'api') });

const mongoose = require('mongoose');
const { User } = require('@librechat/data-schemas').createModels(mongoose);
const { registerUser } = require('~/server/services/AuthService');

const email = 'admin@librechat.local';
const name = 'Admin User';
const username = 'admin';
const password = 'admin123';

(async () => {
  try {
    await mongoose.connect('mongodb://mongodb:27017/LibreChat');
    console.log('Connected to MongoDB');

    const userExists = await User.findOne({ $or: [{ email }, { username }] });
    if (userExists) {
      console.log('');
      console.log('========================================');
      console.log('User already exists!');
      console.log('========================================');
      console.log('');
      console.log('Login Credentials:');
      console.log('  Email:', email);
      console.log('  Username:', username);
      console.log('  Password:', password);
      process.exit(0);
    }

    const user = { email, password, name, username, confirm_password: password, provider: 'local' };
    const result = await registerUser(user, { emailVerified: true });

    if (result.status === 200) {
      // Make user admin
      const createdUser = await User.findOne({ email });
      if (createdUser) {
        createdUser.role = 'ADMIN';
        await createdUser.save();
      }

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
    } else {
      console.error('Error:', result.message);
    }

    process.exit(0);
  } catch (error) {
    console.error('Error:', error.message);
    process.exit(1);
  }
})();

