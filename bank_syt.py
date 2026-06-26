# banking_system.py
import mysql.connector
from datetime import datetime
import hashlib
import re
from typing import Optional, List, Tuple

class DatabaseConnection:
    """Singleton pattern for database connection"""
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance.connection = mysql.connector.connect(
                host="localhost",
                user="root",
                password="your_password",
                database="banking_system"
            )
            cls._instance.cursor = cls._instance.connection.cursor()
            cls._instance._create_tables()
        return cls._instance
    
    def _create_tables(self):
        """Create necessary tables if they don't exist"""
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS customers (
                customer_id INT AUTO_INCREMENT PRIMARY KEY,
                name VARCHAR(100) NOT NULL,
                email VARCHAR(100) UNIQUE NOT NULL,
                phone VARCHAR(15),
                address TEXT,
                password_hash VARCHAR(255) NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS accounts (
                account_id INT AUTO_INCREMENT PRIMARY KEY,
                customer_id INT NOT NULL,
                account_number VARCHAR(20) UNIQUE NOT NULL,
                account_type ENUM('Savings', 'Current', 'Fixed Deposit') NOT NULL,
                balance DECIMAL(15,2) DEFAULT 0.00,
                status ENUM('Active', 'Inactive', 'Closed') DEFAULT 'Active',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (customer_id) REFERENCES customers(customer_id)
            )
        """)
        
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                transaction_id INT AUTO_INCREMENT PRIMARY KEY,
                account_id INT NOT NULL,
                transaction_type ENUM('Deposit', 'Withdrawal', 'Transfer', 'Interest') NOT NULL,
                amount DECIMAL(15,2) NOT NULL,
                source_account VARCHAR(20),
                destination_account VARCHAR(20),
                description TEXT,
                transaction_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (account_id) REFERENCES accounts(account_id)
            )
        """)
        
        self.connection.commit()

class Customer:
    """Customer class representing bank customers"""
    
    def __init__(self, name: str, email: str, phone: str, address: str, password: str):
        self.name = name
        self.email = email
        self.phone = phone
        self.address = address
        self.password_hash = self._hash_password(password)
        self.customer_id = None
        
    @staticmethod
    def _hash_password(password: str) -> str:
        """Hash password using SHA-256"""
        return hashlib.sha256(password.encode()).hexdigest()
    
    @staticmethod
    def validate_email(email: str) -> bool:
        """Validate email format"""
        pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
        return re.match(pattern, email) is not None
    
    @staticmethod
    def validate_phone(phone: str) -> bool:
        """Validate phone number format"""
        pattern = r'^[0-9]{10}$'
        return re.match(pattern, phone) is not None
    
    def save_to_db(self) -> int:
        """Save customer to database and return customer_id"""
        db = DatabaseConnection()
        query = """
            INSERT INTO customers (name, email, phone, address, password_hash)
            VALUES (%s, %s, %s, %s, %s)
        """
        db.cursor.execute(query, (self.name, self.email, self.phone, self.address, self.password_hash))
        db.connection.commit()
        self.customer_id = db.cursor.lastrowid
        return self.customer_id

class Account:
    """Account class representing bank accounts"""
    
    def __init__(self, customer_id: int, account_type: str, initial_balance: float = 0.0):
        self.customer_id = customer_id
        self.account_type = account_type
        self.balance = initial_balance
        self.account_number = self._generate_account_number()
        self.account_id = None
        
    @staticmethod
    def _generate_account_number() -> str:
        """Generate unique account number"""
        import random
        timestamp = datetime.now().strftime('%Y%m%d%H%M%S')
        random_part = ''.join([str(random.randint(0, 9)) for _ in range(6)])
        return f"ACC{timestamp}{random_part}"
    
    def save_to_db(self) -> int:
        """Save account to database and return account_id"""
        db = DatabaseConnection()
        query = """
            INSERT INTO accounts (customer_id, account_number, account_type, balance)
            VALUES (%s, %s, %s, %s)
        """
        db.cursor.execute(query, (self.customer_id, self.account_number, self.account_type, self.balance))
        db.connection.commit()
        self.account_id = db.cursor.lastrowid
        return self.account_id
    
    def deposit(self, amount: float, description: str = "Deposit") -> bool:
        """Deposit money into account"""
        if amount <= 0:
            raise ValueError("Amount must be positive")
        
        db = DatabaseConnection()
        try:
            # Update balance
            db.cursor.execute("""
                UPDATE accounts 
                SET balance = balance + %s 
                WHERE account_id = %s
            """, (amount, self.account_id))
            
            # Record transaction
            db.cursor.execute("""
                INSERT INTO transactions (account_id, transaction_type, amount, description)
                VALUES (%s, %s, %s, %s)
            """, (self.account_id, 'Deposit', amount, description))
            
            db.connection.commit()
            self.balance += amount
            return True
        except mysql.connector.Error as e:
            db.connection.rollback()
            raise Exception(f"Deposit failed: {e}")
    
    def withdraw(self, amount: float, description: str = "Withdrawal") -> bool:
        """Withdraw money from account"""
        if amount <= 0:
            raise ValueError("Amount must be positive")
        if amount > self.balance:
            raise ValueError("Insufficient balance")
        
        db = DatabaseConnection()
        try:
            db.cursor.execute("""
                UPDATE accounts 
                SET balance = balance - %s 
                WHERE account_id = %s
            """, (amount, self.account_id))
            
            db.cursor.execute("""
                INSERT INTO transactions (account_id, transaction_type, amount, description)
                VALUES (%s, %s, %s, %s)
            """, (self.account_id, 'Withdrawal', amount, description))
            
            db.connection.commit()
            self.balance -= amount
            return True
        except mysql.connector.Error as e:
            db.connection.rollback()
            raise Exception(f"Withdrawal failed: {e}")
    
    def transfer(self, target_account_number: str, amount: float, 
                 description: str = "Transfer") -> bool:
        """Transfer money to another account"""
        if amount <= 0:
            raise ValueError("Amount must be positive")
        if amount > self.balance:
            raise ValueError("Insufficient balance")
        
        db = DatabaseConnection()
        try:
            # Get target account
            db.cursor.execute("""
                SELECT account_id, balance FROM accounts 
                WHERE account_number = %s AND status = 'Active'
            """, (target_account_number,))
            target = db.cursor.fetchone()
            
            if not target:
                raise ValueError("Target account not found or inactive")
            
            target_id, target_balance = target
            
            # Update balances
            db.cursor.execute("""
                UPDATE accounts SET balance = balance - %s 
                WHERE account_id = %s
            """, (amount, self.account_id))
            
            db.cursor.execute("""
                UPDATE accounts SET balance = balance + %s 
                WHERE account_id = %s
            """, (amount, target_id))
            
            # Record transactions
            db.cursor.execute("""
                INSERT INTO transactions 
                (account_id, transaction_type, amount, source_account, 
                 destination_account, description)
                VALUES (%s, %s, %s, %s, %s, %s)
            """, (self.account_id, 'Transfer', amount, 
                  self.account_number, target_account_number, description))
            
            db.connection.commit()
            self.balance -= amount
            return True
        except mysql.connector.Error as e:
            db.connection.rollback()
            raise Exception(f"Transfer failed: {e}")

class BankingSystem:
    """Main banking system controller"""
    
    def __init__(self):
        self.db = DatabaseConnection()
        self.current_customer = None
        self.current_account = None
    
    @staticmethod
    def authenticate_customer(email: str, password: str) -> Optional[Tuple[int, int]]:
        """Authenticate customer and return customer_id and account_id if exists"""
        db = DatabaseConnection()
        password_hash = hashlib.sha256(password.encode()).hexdigest()
        
        db.cursor.execute("""
            SELECT c.customer_id, a.account_id 
            FROM customers c
            LEFT JOIN accounts a ON c.customer_id = a.customer_id AND a.status = 'Active'
            WHERE c.email = %s AND c.password_hash = %s
        """, (email, password_hash))
        
        result = db.cursor.fetchone()
        if result:
            return result[0], result[1]
        return None
    
    def create_customer(self, name: str, email: str, phone: str, 
                       address: str, password: str) -> Customer:
        """Create new customer"""
        if not Customer.validate_email(email):
            raise ValueError("Invalid email format")
        if not Customer.validate_phone(phone):
            raise ValueError("Invalid phone number format")
        
        # Check if email already exists
        self.db.cursor.execute("SELECT customer_id FROM customers WHERE email = %s", (email,))
        if self.db.cursor.fetchone():
            raise ValueError("Email already registered")
        
        customer = Customer(name, email, phone, address, password)
        customer.save_to_db()
        return customer
    
    def create_account(self, customer_id: int, account_type: str, 
                      initial_deposit: float = 0.0) -> Account:
        """Create new account for customer"""
        if initial_deposit < 0:
            raise ValueError("Initial deposit cannot be negative")
        
        # Check if customer exists
        self.db.cursor.execute("SELECT customer_id FROM customers WHERE customer_id = %s", (customer_id,))
        if not self.db.cursor.fetchone():
            raise ValueError("Customer not found")
        
        account = Account(customer_id, account_type, initial_deposit)
        account.save_to_db()
        
        if initial_deposit > 0:
            account.deposit(initial_deposit, "Initial deposit")
        
        return account
    
    def get_account_details(self, account_id: int) -> dict:
        """Get account details"""
        self.db.cursor.execute("""
            SELECT account_number, account_type, balance, status, created_at
            FROM accounts
            WHERE account_id = %s
        """, (account_id,))
        
        result = self.db.cursor.fetchone()
        if result:
            return {
                'account_number': result[0],
                'account_type': result[1],
                'balance': result[2],
                'status': result[3],
                'created_at': result[4]
            }
        return None
    
    def get_transaction_history(self, account_id: int, limit: int = 50) -> List[dict]:
        """Get transaction history for an account"""
        self.db.cursor.execute("""
            SELECT transaction_type, amount, source_account, destination_account,
                   description, transaction_date
            FROM transactions
            WHERE account_id = %s
            ORDER BY transaction_date DESC
            LIMIT %s
        """, (account_id, limit))
        
        transactions = []
        for row in self.db.cursor.fetchall():
            transactions.append({
                'type': row[0],
                'amount': row[1],
                'source': row[2],
                'destination': row[3],
                'description': row[4],
                'date': row[5]
            })
        return transactions
    
    def calculate_interest(self, account_id: int, rate: float) -> float:
        """Calculate and add interest to account"""
        account_details = self.get_account_details(account_id)
        if not account_details:
            raise ValueError("Account not found")
        
        interest = account_details['balance'] * rate / 100
        
        if interest > 0:
            account = Account(0, "Savings")  # Dummy account
            account.account_id = account_id
            account.balance = account_details['balance']
            account.deposit(interest, f"Interest @ {rate}%")
        
        return interest

# Banking System Demo
def banking_system_demo():
    """Demonstrate Banking Management System"""
    system = BankingSystem()
    
    print("="*50)
    print("BANKING MANAGEMENT SYSTEM")
    print("="*50)
    
    while True:
        print("\n1. Create Customer")
        print("2. Create Account")
        print("3. Login")
        print("4. Deposit")
        print("5. Withdraw")
        print("6. Transfer")
        print("7. View Account Details")
        print("8. Transaction History")
        print("9. Calculate Interest")
        print("10. Exit")
        
        choice = input("\nEnter choice: ")
        
        if choice == '1':
            try:
                name = input("Name: ")
                email = input("Email: ")
                phone = input("Phone (10 digits): ")
                address = input("Address: ")
                password = input("Password: ")
                
                customer = system.create_customer(name, email, phone, address, password)
                print(f"Customer created successfully! Customer ID: {customer.customer_id}")
            except Exception as e:
                print(f"Error: {e}")
        
        elif choice == '2':
            try:
                customer_id = int(input("Customer ID: "))
                account_type = input("Account Type (Savings/Current/Fixed Deposit): ")
                initial_deposit = float(input("Initial Deposit (0 for minimum): "))
                
                account = system.create_account(customer_id, account_type, initial_deposit)
                print(f"Account created successfully! Account Number: {account.account_number}")
            except Exception as e:
                print(f"Error: {e}")
        
        elif choice == '3':
            try:
                email = input("Email: ")
                password = input("Password: ")
                
                result = BankingSystem.authenticate_customer(email, password)
                if result:
                    customer_id, account_id = result
                    system.current_customer = customer_id
                    system.current_account = account_id
                    print("Login successful!")
                else:
                    print("Invalid credentials!")
            except Exception as e:
                print(f"Error: {e}")
        
        elif choice == '4':
            try:
                if not system.current_account:
                    print("Please login first!")
                    continue
                
                amount = float(input("Amount to deposit: "))
                description = input("Description (optional): ") or "Deposit"
                
                account = Account(0, "Savings")
                account.account_id = system.current_account
                account.balance = system.get_account_details(system.current_account)['balance']
                account.deposit(amount, description)
                print(f"Deposited ₹{amount:.2f} successfully!")
            except Exception as e:
                print(f"Error: {e}")
        
        # ... (continue with other menu options)
        elif choice == '10':
            print("Thank you for using Banking System!")
            break

if __name__ == "__main__":
    banking_system_demo()